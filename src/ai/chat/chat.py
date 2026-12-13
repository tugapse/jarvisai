import os
import sys
from datetime import datetime
from typing import Optional
from prompt_toolkit import PromptSession
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.filters import Condition
from prompt_toolkit.completion import Completer, Completion

import ai.functions as func
from ai.core.events import Events
from ai.color import Color, format_text
from ai.core.llms.base_llm import BaseModel
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"chat.chat.{key}", **kwargs)


class ChatRoles:
    """
    Define constants for user roles in the chat.
    """
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    CONTROL = "control"
    TOOL = "tool"



class PrefixCompleter(Completer):
    """
    A custom completer that provides suggestions for commands (starting with '/')
    and file paths (starting with '@').
    """
    def __init__(self, commands: list[str]):
        """
        Initializes the PrefixCompleter.

        Args:
            commands: A list of predefined command strings to suggest.
        """
        self.commands = commands

    def get_completions(self, document, complete_event):
        """
        Generates completion suggestions based on the text before the cursor.

        Args:
            document: The current document state.
            complete_event: The event triggering the completion.
        """
        text = document.text_before_cursor
        
        if text.startswith('/'):
            for cmd in self.commands:
                if cmd.startswith(text):
                    yield Completion(cmd, start_position=-len(text))
        
        elif text.startswith('@'):
            query = text[1:]
            yield from self._file_completion(query)

    def _file_completion(self, query: str):
        """
        Handles file path completion suggestions when the input starts with '@'.

        Args:
            query: The partial path/filename being typed after '@'.
        """
        # '/' works as a separator everywhere (Windows accepts both): it is what suggestions use,
        # and a typed '\' counts as one. dirname keeps its trailing '/', so '@/' is the root.
        head, sep, partial_name = query.replace(os.sep, "/").rpartition("/")
        dirname = head + sep

        search_dir = dirname if dirname else "."
        
        if not os.path.isdir(search_dir):
            return

        try:
            entries = []
            for entry in os.scandir(search_dir):
                # Hidden entries only when the user starts typing a dot.
                if entry.name.startswith('.') and not partial_name.startswith('.'):
                    continue
                if entry.name.startswith(partial_name):
                    try:
                        is_dir = entry.is_dir()
                    except OSError:
                        is_dir = False
                    entries.append((not is_dir, entry.name.lower(), entry.name, is_dir))
        except OSError:
            return

        # Folders first, then files, alphabetically. A bare '@' lists the current folder.
        for _, _, name, is_dir in sorted(entries):
            full_path = dirname + name
            # Folders end with a separator so the next completion browses inside them.
            yield Completion(full_path + "/" if is_dir else full_path,
                             start_position=-len(query),
                             display=name + "/" if is_dir else name)



class Chat(Events):
    """
    Define the chat class that handles user input and outputs.
    Manages the conversational state, command execution, and file attachment workflow.
    """

    EVENT_CHAT_SENT = "chat_sent"
    EVENT_COMMAND_STARTED = "command_started"
    EVENT_OUTPUT_REQUESTED = "output_requested"
    EVENT_MESSAGES_UPDATED = "messages_updated"
    EVENT_AGENT_RUN_REQUESTED = "agent_run_requested"

    def __init__(self, commands: Optional[list[str]] = None, agents: Optional[list[str]] = None):
        """
        Initializes the Chat session.

        Args:
            commands: Optional list of predefined commands for prefix completion.
            agents: Optional list of agent names for prefix completion.
        """
        super().__init__()
        self.terminate = False
        self.terminate_tokens = ["quit", "q"]
        self.running_command = False
        self.waiting_for_response = False
        self.messages = []
        self.images: list[str] = []
        self.current_message = ""
        self.user_prompt = ("\n" + _t("label.user_prompt") + " ")
        self.assistant_prompt = (_t("label.assistant_prompt") + " ")
        self.max_chat_log = 50
        self.cache_messages = True
        self.current_prompt = ""
        self.session_chat_filepath = None
        
        self.agent_mode_active = False
        self.multiline_mode = False
       
        # Completion setup
        self.commands = commands or []
        self.agents = agents or []
        self.attached_files: list[str] = [] # Track files separately
        self.completer = PrefixCompleter(self.commands)
        
        # New state for deferred file attachment
        self.pending_files: dict[str, str] = {} # {path: content}
        
        # Top Bar State
        self.top_bar_content: list[str] = [] # Array of strings for the top bar
        
        prompt_output = (
            DummyOutput()
            if sys.platform == "win32" and not sys.stdout.isatty()
            else None
        )
        self.prompt_session = PromptSession(
            history=InMemoryHistory(),
            output=prompt_output,
        )
        self.kb = KeyBindings()
        self._setup_key_bindings()


    def update_suggestions(self, commands: Optional[list[str]] = None, agents: Optional[list[str]] = None):
        """
        Updates the command and agent lists dynamically.

        Args:
            commands: Optional list of new commands.
            agents: Optional list of new agents.
        """
        if commands is not None:
            self.commands = commands
        if agents is not None:
            self.agents = agents


    def _setup_key_bindings(self):
        """
        Sets up keyboard shortcuts for the chat session, specifically toggling multiline mode.
        """
        @self.kb.add('escape', 'enter')
        def _(event):
            self.multiline_mode = not self.multiline_mode


    def _get_prompt_text(self):
        """
        Generates the text displayed in the input prompt, incorporating status indicators.

        Returns:
            ANSI formatted string representing the current prompt state.
        """
        file_status = (" " + _t("label.file_pending_status", pending_files=len(self.pending_files))) if self.pending_files else ""

        if self.agent_mode_active:
            return ANSI(format_text((_t("label.agent_task_prompt", file_status=file_status) + " "), Color.PURPLE) + format_text(self.current_message, Color.WHITE))

        if self.multiline_mode:
            return ANSI(format_text((_t("label.multiline_user_prompt", file_status=file_status) + " "), Color.BLUE) + format_text(self.current_message, Color.WHITE))
        return ANSI(format_text(f"{self.user_prompt}{file_status}", Color.BLUE) + format_text(self.current_message, Color.WHITE))


    def _get_bottom_toolbar(self):
        """
        Generates the content for the bottom toolbar, indicating the current operational status.

        Returns:
            ANSI formatted string representing the status bar.
        """
        if self.waiting_for_response:
            return ANSI(format_text(("  " + _t("status.processing") + " "), Color.YELLOW))
        if self.running_command:
            return ANSI(format_text(("  " + _t("status.command_in_progress") + " "), Color.CYAN))
        if self.multiline_mode:
            return ANSI(format_text(("  " + _t("status.multiline_active") + " "), Color.BLUE))
        
        pending_display = (" " + _t("label.file_pending_status", pending_files=len(self.pending_files))) if self.pending_files else ""
        return ANSI(format_text(("  " + _t("status.ready_prompt", pending_display=pending_display)), Color.WHITE))

    def _add_message(self, message_dict: dict):
        """
        Adds a message to the chat log, respecting the maximum log size.

        Args:
            message_dict: The message dictionary to add.
        """
        if self.cache_messages:
            self.messages.append(message_dict)
            self._check_messages_size(self.max_chat_log)

    def _reset_chat(self):
        """
        Resets the entire chat session state, clearing messages and pending files.
        """
        self.messages = []
        self.pending_files = {} # Clear pending files on chat reset
        self.top_bar_content = [] # Clear top bar on chat reset

    def _check_messages_size(self, max_messages):
        """
        Ensures the chat log does not exceed the maximum allowed number of messages.

        Args:
            max_messages: The maximum number of messages to retain.
        """
        if len(self.messages) > max_messages:
            self.messages.pop(0)

    def loop(self):
        """
        The main execution loop for the chat interface. Continues until termination is signaled.
        """
        while not self.terminate:
            self.process_loop_frame()

    def process_loop_frame(self):
        """
        Processes a single frame of the chat loop: prompts for input, handles input, and updates state.
        """
        if not self.running_command and not self.waiting_for_response:
            try:
                user_input = self.prompt_session.prompt(
                    self._get_prompt_text,
                    multiline=Condition(lambda: self.multiline_mode),
                    key_bindings=self.kb,
                    bottom_toolbar=self._get_bottom_toolbar,
                    completer=self.completer,
                    complete_while_typing=True 
                )
            except (KeyboardInterrupt, EOFError):
                self.terminate_chat()
                return

            # Clear the line after input to prevent residual text from the previous prompt
            print("\r" + " " * 80 + "\r", end="") 

            user_input_stripped = user_input.strip()
            if not user_input_stripped:
                return

            # Handle File Attachment Logic (Deferred)
            if user_input_stripped.startswith('@'):
                self._handle_file_attachment(user_input_stripped)
                return

            self.multiline_mode = False

            # If agent mode is active, treat the input as the task
            if self.agent_mode_active:
                final_task_content = user_input_stripped
                if self.pending_files:
                    file_context = "\n\n--- Attached Files ---\n"
                    for path, content in self.pending_files.items():
                        file_context += f"File: {path}\nContent:\n{content}\n---\n"
                    final_task_content = file_context + user_input_stripped
                
                self.agent_mode_active = False # Reset after capturing task
                self.trigger(self.EVENT_AGENT_RUN_REQUESTED, final_task_content)
                self.running_command = True
                
                # Clear pending files after assigning to task
                self.pending_files = {}
                return

            if user_input_stripped.startswith("/"):
                self.run_command(user_input_stripped)
            else:
                # If there are pending files, combine them with the current message
                final_message_content = user_input_stripped
                if self.pending_files:
                    file_context = "\n\n--- Attached Files ---\n"
                    for path, content in self.pending_files.items():
                        file_context += f"File: {path}\nContent:\n{content}\n---\n"
                    final_message_content = file_context + user_input_stripped
                
                self.send_chat(final_message_content)
                # Clear pending files after sending
                self.pending_files = {}



    def _handle_file_attachment(self, input_text: str):
        """
        Handles file attachment requests starting with '@'. Reads the file content and stages it.

        Args:
            input_text: The full input string starting with '@'.
        """
        file_path = input_text[1:].strip()
        if os.path.isfile(file_path):
            try:
                with open(file_path, 'r') as f:
                    content = f.read()
                # Store path and content in pending_files instead of sending immediately
                self.pending_files[file_path] = content
                func.out(format_text(_t("warn.file_staged", file_path=os.path.basename(file_path)), Color.YELLOW))
            except Exception as e:
                func.out(format_text(_t("error.file_read_error", e=e), Color.RED))
        else:
            func.out(format_text(_t("error.invalid_file_path"), Color.RED))


    def send_chat(self, message_content: str):
        """
        Sends the user's message to the assistant, updating the UI state.

        Args:
            message_content: The content of the message to send.
        """
        self.waiting_for_response = True
        self._add_message(BaseModel.create_message(ChatRoles.USER, message_content))
        func.out(format_text(self.assistant_prompt, Color.GREEN), end="", flush=True)
        self.trigger(self.EVENT_CHAT_SENT, message_content)

    def output_requested(self, message):
        """
        Handles an event requesting output from the system.

        Args:
            message: The message object containing the requested output.
        """
        self.trigger(self.EVENT_OUTPUT_REQUESTED, message)

    def start_command(self, message):
        """
        Triggers the start of a command execution process.

        Args:
            message: The command string received.
        """
        self.trigger(self.EVENT_COMMAND_STARTED, message)

    def run_command(self, message):
        """
        Executes predefined commands based on the input string.

        Args:
            message: The command string to execute.
        """
        if message == "/clear":
            self._reset_chat()
            func.out(format_text(_t("status.chat_cleared"), Color.BLUE))
            self.running_command = False
        elif message.startswith("/agent"):
            self.agent_mode_active = True
            func.out(format_text(_t("status.agent_mode_activated"), Color.PURPLE))
            self.running_command = False
        elif self.events.get(self.EVENT_COMMAND_STARTED):
            # A listener (e.g. ChatCommandInterceptor) runs it and calls terminate_command().
            self.running_command = True
            self.start_command(message)
        else:
            # Nobody handles other commands: say so instead of waiting forever.
            func.out(format_text(_t("error.unknown_command", message=message.split()[0]), Color.RED))
            self.running_command = False

    def terminate_chat(self):
        """
        Sets the termination flag for the chat loop.
        """
        self.terminate = True
        func.out(format_text(("\n" + _t("status.chat_terminated")), Color.BLUE))

    def terminate_command(self):
        """
        Resets the running command state.
        """
        self.running_command = False

    def chat_finished(self):
        """
        Called when the assistant has finished generating a response. Updates state and logs the final message.
        """
        self.waiting_for_response = False  
        self._add_message(
            BaseModel.create_message(ChatRoles.ASSISTANT, self.current_message.strip())
        )
        self.current_message = ""  

    def save_chat_history(self, chat_log_folder=None):
        """
        Saves the current chat history to a specified folder.
        """
        pass