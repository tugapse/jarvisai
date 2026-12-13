import os
import threading
from typing import Callable, Dict, Any, List, Optional

import ai.functions as func
from ai.agents import response_format as response_format_module
from ai.agents.xml_response_parser import ResponseParser
from ai.core.llms.base_llm import BaseModel
from ai.chat.chat import ChatRoles
from ai.direct import ask
from ai.services.directory_manager import DirectoryManager
from ai.core.llms.api_retry import LLMAPIError

# Whole-call retries when a stream drops after output started (cannot be resumed).
PARTIAL_STREAM_RETRIES = 2

DEFAULT_OUTPUT_NAME = "llm_output_active.md"

_CALL_LOCKS_GUARD = threading.Lock()


def llm_call_lock(llm: Any) -> "threading.RLock":
    """
    The lock every agent call on ``llm`` holds while it sets the engine's per-call state
    (``system_prompt``, ``intercept_tools``) and generates. Engines read that state from the shared
    model object, so two agent runs on one model must not interleave their calls; generation is
    one at a time on the GPU anyway (GenerationSlot), so this costs no throughput there.

    Args:
        llm: The LLM instance to acquire the lock for.

    Returns:
        A threading.RLock instance associated with the LLM.
    """
    with _CALL_LOCKS_GUARD:
        lock = getattr(llm, "_agent_call_lock", None)
        if lock is None:
            lock = threading.RLock()
            try:
                setattr(llm, "_agent_call_lock", lock)
            except (AttributeError, TypeError):
                pass  # an object that takes no attributes: each call gets its own (no sharing)
        return lock

class LLMConnector:
    """
    Manages the connection and communication interface with a Language Model (LLM).

    This class handles loading system prompts, configuring agent constraints,
    executing LLM calls for structured (XML) or raw text generation, and parsing
    the resulting responses using a dedicated parser.
    """
    def __init__(self, llm_instance: BaseModel, parameter_mode: str = "xml"):
        """
        Initializes the LLMConnector.

        Args:
            llm_instance: An instance of the BaseModel representing the LLM.
            parameter_mode: The mode for communication (e.g., "xml").
        """
        self.llm = llm_instance
        # Initialize the new strict parser here
        self.parser = ResponseParser()
        self.directory_manager = DirectoryManager()
        # Optional per-token callback (set by interactive UIs for live progress).
        self.on_token: Optional[Callable[[str], None]] = None
        # Where the raw answer is written (in system/logs/output). Server runs get their own name,
        # so concurrent runs never read each other's answer.
        self.output_name: str = DEFAULT_OUTPUT_NAME
        # Set when the run is cancelled: a call still waiting for the model returns at once.
        self.cancel_event: Optional[threading.Event] = None
        self._in_call = False  # this connector holds the model (its generation is the running one)
        # Extra instructions from the client (e.g. a persona picked in an editor), appended to
        # every agent's system prompt of the run.
        self.extra_system_prompt: str = ""
        
    def get_context_limit(self) -> int:
        """
        Retrieves the maximum context window size supported by the LLM.

        Returns:
            The maximum context window size as an integer.
        """
        return self.llm.token_info_count.max_context_window
    
    def get_max_tokens(self) -> int:
        """
        Retrieves the maximum number of tokens the LLM can generate in a single response.

        Returns:
            The maximum output token count as an integer.
        """
        return self.llm.token_info_count.max_output_tokens

    def send_request(self, json_input: Dict[str, Any], system_prompt_path: str, agent_config: Optional[Dict[str, Any]] = None,
                     response_format: str = response_format_module.DEFAULT_FORMAT) -> Dict[str, Any]:
        """
        Sends a structured request to the LLM, typically expecting an XML response.

        The system prompt is loaded from a file, and agent constraints (tools, targets)
        are dynamically injected into the system prompt if provided in agent_config.

        Args:
            json_input: A dictionary containing the primary input context for the agent.
            system_prompt_path: The file path to the base system prompt.
            agent_config: Optional configuration dictionary containing tool definitions
                           and allowed targets for the agent.
            response_format: ``xml`` or ``plain`` (see ai.agents.response_format): which output
                           rules are injected and which parser reads the answer.

        Returns:
            A dictionary containing the parsed result from the LLM, including status and response.
        """
        func.debug(f"Loading system prompt: {system_prompt_path}")
        
        try:
            with open(system_prompt_path, "r", encoding="utf-8") as f:
                system_content = f.read()
        except Exception as e:
            func.error(f"Failed to read prompt file: {e}")
            return {"status": "FAILED", "error": f"Prompt error: {e}"}

        if agent_config:
            system_content = system_content.replace("{{TOOLS}}", self.load_tools_descriptions(agent_config))

        # The same final prompt goes to llm.system_prompt and to the system message: some
        # backends (e.g. Jarvis) send the message, others (e.g. Gemini) read the attribute.
        if response_format == response_format_module.PLAIN and response_format_module.looks_xml_only(system_content):
            func.log(f"LLMConnector: {os.path.basename(system_prompt_path)} describes the XML format itself; "
                     "the plain rules may confuse the model. Use a prompt without an XML schema.", level="WARN")
        system_content = self.load_system_prompt_agent_output_rules(system_content, response_format)
        if self.extra_system_prompt.strip():
            system_content += ("\n\n# INSTRUCTIONS FROM THE USER'S CLIENT\n"
                               "They shape what you write for the user (the text of your answer to the user) "
                               "and how you work. They never change the output protocol above: keep every "
                               "section and tool call exactly as it describes, and write nothing after a "
                               "tool call's ARGS.\n\n"
                               + self.extra_system_prompt.strip())


        messages = [
            BaseModel.create_message(ChatRoles.SYSTEM, system_content),
            BaseModel.create_message(ChatRoles.USER, f"<context>{str(json_input)}</context>"),
        ]

        attempt = 0
        while True:
            try:
                raw_response = self._execute_llm_call(messages)
                break
            except LLMAPIError as e:
                attempt += 1
                if e.transient and e.partial and attempt <= PARTIAL_STREAM_RETRIES:
                    func.log(f"LLMConnector: stream interrupted mid-response, re-running the call ({attempt}/{PARTIAL_STREAM_RETRIES}).", level="WARN")
                    continue
                # Not the model's fault: report it as an API failure, not a malformed response.
                return {"status": "FAILED", "api_error": True, "transient": e.transient, "error": e.user_message()}
        
        # Using the new strict parser
        parser = self.parser if response_format == response_format_module.XML else self._parser_for(response_format)
        parsed = parser.parse(raw_response)

        if parsed.get("status") == "FAILED":
            raw_Content = parsed.get("response_to_user", None)

            if not raw_Content:
                func.error(f"{response_format.upper()} Parsing Failed: {parsed.get('error')}")
            else:
                func.out(raw_Content)
        return parsed

    def load_tools_descriptions(self, agent_config):
        """
        Generates the string description of available tools and constraints based on agent configuration.

        Args:
            agent_config: The configuration dictionary containing tool and target information.

        Returns:
            A string containing the formatted tool and constraint descriptions.
        """
        allowed_tools = agent_config.get("tools", [])
        tool_descriptions = agent_config.get("tool_descriptions", "")
        allowed_targets = agent_config.get("allowed_targets", ["STOP"])
            
        injection = [
                "\n\n--- DYNAMIC CONSTRAINTS ---",
                f"AVAILABLE TOOLS:\n{tool_descriptions}" if allowed_tools else "AVAILABLE TOOLS: None.",
                "ALLOWED AGENT TARGETS:\n" + self.describe_targets(allowed_targets, agent_config.get("name")),
            ]
        return "\n".join(injection)

    @staticmethod
    def describe_targets(allowed_targets, agent_name=None) -> str:
        """
        One line per allowed target with what choosing it does. The agent's own name is shown
        as SELF, the only target that takes another turn (and only together with a tool call).

        Args:
            allowed_targets: A list of target identifiers allowed for the agent.
            agent_name: The name of the agent itself.

        Returns:
            A string detailing the allowed targets.
        """
        own = str(agent_name or "").upper()
        lines = []
        if own:
            lines.append(f"- SELF (you, {own}): take another turn. Only together with a tool call.")
        for target in allowed_targets or []:
            t = str(target).upper()
            if t in ("SELF", own):
                if not own:
                    lines.append("- SELF (you): take another turn. Only together with a tool call.")
                continue
            if t == "USER":
                lines.append("- USER: deliver your answer or question to the user and end your turn.")
            elif t == "STOP":
                lines.append("- STOP: the whole task is finished; end the run (put the final report in response_to_user).")
            else:
                lines.append(f"- {t}: hand the work to the {t} agent (describe it in message_to_target).")
        return "\n".join(lines) if lines else "- STOP"
    
    def _parser_for(self, fmt: str):
        """
        Retrieves or creates the appropriate response parser based on the format string.

        Args:
            fmt: The response format string (e.g., "xml", "plain").

        Returns:
            An instance of the required ResponseParser.
        """
        parsers = self.__dict__.setdefault("_parsers", {})
        if fmt not in parsers:
            parsers[fmt] = response_format_module.make_parser(fmt)
        return parsers[fmt]

    def load_system_prompt_agent_output_rules(self, system_content, fmt: str = "xml"):
        """
        Injects specific agent output rules into the system prompt based on the response format.

        Args:
            system_content: The base system prompt content.
            fmt: The response format string.

        Returns:
            The system content string with injected rules, or the original content if rules are missing.
        """
        directory_manager = DirectoryManager()
        rules_file = response_format_module.RULES_FILES.get(fmt, response_format_module.RULES_FILES["xml"])
        agent_output_rules_path = os.path.join(directory_manager.get_system_dir(), "inject", rules_file)
        if os.path.exists(agent_output_rules_path):
            with open(agent_output_rules_path, "r", encoding="utf-8") as f:
                agent_output_rules = f.read()
            return system_content.replace("{{AGENT_OUTPUT_RULES}}", agent_output_rules)
        
        func.debug("Agent output rules file not found. Proceeding without injecting rules.")
        return system_content.replace("{{AGENT_OUTPUT_RULES}}", "")

    
    def send_raw_request(self, payload: Dict[str, Any], system_prompt: str = "") -> str:
        """
        Bypasses structured parsing for raw code/text generation.

        This method sends a direct instruction and context to the LLM without
        applying the strict XML parsing logic.

        Args:
            payload: A dictionary containing 'task_context' and 'instruction'.
            system_prompt: The system prompt to use for this specific call.

        Returns:
            The raw string response generated by the LLM.
        """
        messages = [
            BaseModel.create_message(ChatRoles.SYSTEM, system_prompt),
            BaseModel.create_message(ChatRoles.USER, 
                f"CONTEXT:\n{payload.get('task_context')}\n\n"
                f"INSTRUCTION:\n{payload.get('instruction')}"
            )
        ]
        try:
            return self._execute_llm_call(messages).strip()
        except LLMAPIError as e:
            func.error(f"LLMConnector: raw request failed: {e.user_message()}")
            return ""

    def stop_generation(self) -> None:
        """Stops this connector's generation, only if it is the one running on the model."""
        if self._in_call:
            stop_event = getattr(self.llm, "stop_generation_event", None)
            if stop_event is not None:
                stop_event.set()

    def _execute_llm_call(self, messages: List[Dict[str, str]]) -> str:
        """
        Runs one call under the model's agent call lock, with the engine's ``system_prompt``
        set from the call's system message (engines read the attribute, some drop the message).

        Args:
            messages: A list of message dictionaries to send to the LLM.

        Returns:
            The raw string response content from the LLM execution.
        """
        system = next((m.get("content", "") for m in messages if m.get("role") == ChatRoles.SYSTEM), None)
        with llm_call_lock(self.llm):
            if self.cancel_event is not None and self.cancel_event.is_set():
                return ""  # cancelled while waiting for the model: the loop stops on it
            if system is not None:
                self.llm.system_prompt = system
            self._in_call = True
            try:
                return self._generate(messages)
            finally:
                self._in_call = False

    def _generate(self, messages: List[Dict[str, str]]) -> str:
        """
        Executes the LLM call using the underlying ask function and captures the output
        to a temporary file for reliable retrieval.

        Args:
            messages: A list of message dictionaries to send to the LLM.

        Returns:
            The content read from the output file, or an empty string if an error occurs.
        """
        output_filename = os.path.join(self.directory_manager.get_system_logs_directory(), "output", self.output_name)

        # The whole answer is parsed afterwards: the chat's tool interception must not cut the
        # stream at a '____' (the plain format starts with one) or a '<|'.
        intercepting = getattr(self.llm, "intercept_tools", True)
        self.llm.intercept_tools = False
        try:
            ask(
                self.llm, 
                messages, 
                hide_think_anim=True, 
                print_output=False, 
                output_filename=output_filename, 
                write_to_file=True,
                stream=True,
                on_token=self.on_token
            )
            
            if os.path.exists(output_filename):
                with open(output_filename, "r", encoding="utf-8") as f:
                    content = f.read()
                return content
            else:
                func.error("LLM execution finished but output file was not created.")
                return ""
                
        except LLMAPIError:
            raise
        except Exception as e:
            func.error(f"LLM Execution failed: {e}")
            if os.path.exists(output_filename):
                os.remove(output_filename)
            return ""
        finally:
            self.llm.intercept_tools = intercepting