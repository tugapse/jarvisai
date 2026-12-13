import json
import os

import ai.functions as func
from ai.chat.chat import Chat
from ai.color import Color
from ai.extras import ConsoleChatReader
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"chat.chat_command_interceptor.{key}", **kwargs)


class ChatCommandInterceptor:
    """
    This class is responsible for intercepting and handling commands in a chat session.
    
    Attributes:
        - chat (Chat): The chat object that this interceptor is attached to.
        - root_folder (str): The root folder where chat sessions are stored.
        - extra_commands (list): A list of custom commands that this interceptor handles.
    """

    def __init__(self, chat: Chat, root_folder: str) -> None:
        """
        Initializes the ChatCommandInterceptor with a chat object and a root folder.

        Args:
            chat (Chat): The chat object to attach this interceptor to.
            root_folder (str): The root folder where chat sessions are stored.
        """
        self.chat = chat
        self.root_folder = root_folder
        self.extra_commands = []
        self.chat.add_event(Chat.EVENT_COMMAND_STARTED, self.run)

    def run(self, command_text: str) -> None:
        """
        Handles a command by splitting it into parts and determining what action to take.

        Args:
            command_text (str): The text of the command to handle.
        """
        parts = command_text.split()
        command = parts[0] if parts else ""
        try:
            if command in ("/save", "/load"):
                name = self._session_name(parts[1] if len(parts) > 1 else "")
                if not name:
                    func.out(_t("help.usage_save", command=command), level="WARNING")
                elif command == "/save":
                    self.save_session(name)
                else:
                    self.load_session(name)
            elif command == "/list":
                self.list_sessions()
            elif command in self.extra_commands:
                self.handle_extra_command(command_text)
            else:
                func.out(_t("help.unknown_command", command=command, COMMANDS=', '.join(self.COMMANDS)), level="WARNING")
        except Exception as e:
            func.error(_t("error.command_failed", command=command, e=e))
        finally:
            self.chat.terminate_command()

    COMMANDS = ("/save NAME", "/load NAME", "/list", "/clear", "/agent")

    @staticmethod
    def _session_name(raw: str) -> str:
        """
        A file name inside the sessions folder: no folders ('../x' -> 'x'), '.json' added.

        Args:
            raw (str): The raw input string potentially containing a path.

        Returns:
            str: The sanitized and formatted filename.
        """
        name = os.path.basename((raw or "").strip().replace("\\", "/"))
        if not name or name in (".", ".."):
            return ""
        return name if name.endswith(".json") else f"{name}.json"
    
    def handle_extra_command(self, command:str):
        """
        Placeholder method for handling custom, extra commands.

        Args:
            command (str): The full command string to handle.

        Raises:
            NotImplementedError: If the specific command handler is not implemented.
        """
        raise NotImplementedError(self.handle_extra_command)

    def save_session(self, filename: str) -> None:
        """
        Saves the current chat session to a file.

        Args:
            filename (str): The name of the file to save the session to.
        """
        os.makedirs(self.root_folder, exist_ok=True)

        with open(os.path.join(self.root_folder, filename), 'w') as f:
            json.dump(self.chat.messages, f)
            func.out(_t("status.session_saved"),level="INFO")

    def load_session(self, filename: str) -> None:
        """
        Loads a chat session from a file.

        Args:
            filename (str): The name of the file to load the session from.
        """

        if not os.path.exists(os.path.join(self.root_folder, filename)):
            func.out(_t("warn.session_not_found"),level="WARNING")
            return
        with open(os.path.join(self.root_folder, filename), 'r') as f:
            self.chat.messages = json.load(f)
            reader = ConsoleChatReader(filename)
            for message in self.chat.messages:
                reader._print_chat(message)
            func.out(_t("status.session_loaded"),level="WARNING")

    def list_sessions(self) -> None:
        """
        Lists all chat sessions stored in the root folder.
        """
        if not os.path.isdir(self.root_folder):
            func.out(_t("help.no_sessions"))
            return
        files_list = sorted(file for file in os.listdir(self.root_folder) if os.path.isfile(os.path.join(self.root_folder, file)))
        func.out((_t("label.session_list_header") + " "))
        for file in files_list:
            func.out(Color.PURPLE + " - " + file + Color.RESET)