"""I/O abstraction for the agent orchestrator.

The orchestrator never talks to the terminal directly. It emits ``AgentEvent``
objects and asks for permission / user input through an ``AgentIO`` instance.

* ``ConsoleIO`` reproduces the classic one-shot ``--agent`` terminal output
  (``TerminalUI`` + blocking ``input()``).
* The interactive chat UI provides its own implementation (see
  ``ai.agents.chat_ui.bridge.ChatIO``).
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

import ai.functions as func
from ai.color import Color
from ai.agents.terminal_ui import TerminalUI
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a locale key into a localized string.

    Args:
        key: The translation key to look up.
        **kwargs: Additional keyword arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"agents.agent_io.{key}", **kwargs)


class AgentEventType(str, Enum):
    """Kinds of events emitted by the orchestrator."""
    HEADER = "header"            # Section header (pipeline start / resume / fatal loop)
    STATUS = "status"            # Agent X is now working on Y (live, not committed)
    LLM_REQUEST = "llm_request"  # A model call is about to start
    THOUGHT = "thought"          # Agent reasoning (only when AGENT_THOUGHT is enabled)
    MESSAGE = "message"          # response_to_user
    QUESTION = "question"        # Agent targets USER and wants an answer
    TOOL_CALL = "tool_call"      # A tool is about to run
    TOOL_RESULT = "tool_result"  # A tool finished (or was refused)
    INFO = "info"                # Step / informational log line
    ERROR = "error"              # Something went wrong


@dataclass
class AgentEvent:
    """A single event emitted by the orchestrator."""
    type: AgentEventType
    agent: Optional[str] = None
    text: str = ""
    data: Dict[str, Any] = field(default_factory=dict)


# Permission answers
PERMISSION_YES = "y"
PERMISSION_NO = "n"
PERMISSION_ALWAYS = "a"


class AgentIO:
    """
    Base I/O channel. Subclasses override what they need.

    Attributes:
        blocking_user_input: When True, a USER-targeted question is answered
            inline via ``request_user_input`` and the loop keeps going. When
            False, the loop ends the turn and returns ``awaiting_user`` so the
            caller can collect the answer as the next chat message. An empty
            answer ends the turn too.
        one_shot: If True, the pipeline uses the one-shot tools when available.
        can_ask_permission: Determines if permission requests can reach a person.
    """
    blocking_user_input: bool = True
    # One-shot runs (``ai agent -m``/``-t``) use the pipeline's ``oneshot_hil_tools`` when it has one.
    one_shot: bool = False
    # Whether request_permission can actually reach a person.
    can_ask_permission: bool = True

    def emit(self, event: AgentEvent) -> None:
        """
        Receives an orchestrator event and handles its display/logging.

        Args:
            event: The AgentEvent object emitted by the orchestrator.
        """
        pass

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
        """
        Asks whether a gated tool may run.

        Args:
            tool: The name of the tool being requested.
            params: The parameters for the tool call.

        Returns:
            A string representing the user's choice: 'y', 'n', or 'a'.
        """
        return PERMISSION_NO

    def request_user_input(self, agent: str, prompt: str) -> str:
        """
        Asks the user a question and returns the answer (blocking mode only).

        Args:
            agent: The agent asking the question.
            prompt: The question text to display to the user.

        Returns:
            The user's response as a string. An empty string ends the turn.
        """
        return ""


class ConsoleIO(AgentIO):
    """
    Implements I/O for classic terminal behaviour, typically used by one-shot
    ``--agent`` runs.
    """
    blocking_user_input = True

    def emit(self, event: AgentEvent) -> None:
        """
        Handles the display of an AgentEvent in the console using TerminalUI.

        Args:
            event: The AgentEvent object to emit.
        """
        t = event.type
        if t == AgentEventType.HEADER:
            TerminalUI.header(event.text, event.data.get("subtitle", ""))
        elif t == AgentEventType.STATUS:
            # Print the agent's own status as soon as it arrives; progress updates only
            # on the first step of a run (before the agent has reported anything).
            if event.data.get("fresh", True) or event.data.get("iteration") == 1:
                TerminalUI.status(event.agent or "", event.text)
        elif t == AgentEventType.THOUGHT:
            TerminalUI.message(event.agent or "", event.text, Color.DIM)
        elif t == AgentEventType.MESSAGE:
            TerminalUI.message(event.agent or "", event.text, Color.NORMAL_WHITE)
        elif t == AgentEventType.QUESTION:
            TerminalUI.message(event.agent or "", event.text, Color.NORMAL_CYAN)
        elif t == AgentEventType.TOOL_CALL:
            # Gated tools were already announced by the authorization box.
            if not event.data.get("gated"):
                TerminalUI.agent_step(_t("status.tool_call", event=event.data.get('tool'), event1=event.data.get('params')))
        elif t == AgentEventType.INFO:
            TerminalUI.log_step(event.text, event.data.get("status", "INFO"))
        elif t == AgentEventType.ERROR:
            func.error(event.text)
        # LLM_REQUEST / TOOL_RESULT: silent in classic mode

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
        """
        Prompts the user via the console to authorize a gated tool call.

        Args:
            tool: The name of the tool.
            params: The parameters for the tool.

        Returns:
            The user's choice ('y', 'n', or 'a').
        """
        from ai.agents.tool_preview import describe_tool_request

        func.out(f"\n{Color.BLUE} {Color.YELLOW}AUTHORIZATION REQUIRED{Color.RESET} ")
        for line in describe_tool_request(tool, params):
            func.out(line)
        func.out(f"{Color.RESET}")
        choice = input("Allow? ( y / n / (a)lways ): ").lower().strip()
        if choice in ("a", "all", "always"):
            return PERMISSION_ALWAYS
        if choice in ("y", "yes"):
            return PERMISSION_YES
        return PERMISSION_NO

    def request_user_input(self, agent: str, prompt: str) -> str:
        """
        Prompts the user for input via the console.

        Args:
            agent: The agent asking the question.
            prompt: The prompt text to display.

        Returns:
            The stripped input provided by the user.
        """
        return input(f"{Color.BLUE} {Color.RESET}").strip()