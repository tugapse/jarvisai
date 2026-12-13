from enum import Enum
import json
import logging
import os
from os.path import exists, dirname
import shutil
import pathlib
from typing import Any, TypeVar, Generic, Optional, overload

T = TypeVar("T")



# Runtime data the app writes under assets/templates when run from a source checkout
# (see .gitignore). Never copied into a user directory.
RUNTIME_TEMPLATE_DIRS = {
    "system/frontend", "system/logs", "system/pids", "system/workspace", "workspace", "user/server",
}

class ProgramSetting(Enum):
    """
    Defines all possible configuration keys used throughout the program.
    Each member represents a specific setting that can be loaded or saved.
    """
    MODEL_CONFIG_NAME = "MODEL_CONFIG_NAME"
    ROOT_DIRECTORY = "ROOT_DIRECTORY"
    SYSTEM_PROMPT_FILE = "SYSTEM_PROMPT_FILE"
    LOCALE = "LOCALE"  # Interface language, e.g. pt-PT (default: the machine's language; JARVIS_LOCALE env wins)

    PATHS_LOGS = "PATHS_LOGS"
    PATHS_SYSTEM_TEMPLATES = "PATHS_SYSTEM_TEMPLATES"
    PATHS_WORKSPACES = "PATHS_WORKSPACES"
    PATHS_INJECT_TEMPLATES = "PATHS_INJECT_TEMPLATES"

    PRINT_LOG = "PRINT_LOG"
    PRINT_DEBUG = "PRINT_DEBUG"
    PRINT_OUTPUT = "PRINT_OUTPUT"

    THINKING_MODE = "THINKING_MODE"
    PRINT_MODE = "PRINT_MODE"
    TOKENS_PER_PRINT = "TOKENS_PER_PRINT"
    ENABLE_THINKING_DISPLAY = "ENABLE_THINKING_DISPLAY"

    AGENT_THOUGHT = "AGENT_THOUGHT"
    HIL_TOOLS="HIL_TOOLS"
    AGENT_TOOL_RESULT_MAX_CHARS = "AGENT_TOOL_RESULT_MAX_CHARS"  # Longest tool result put in an agent payload (0 = no limit)
    AGENT_RESPONSE_FORMAT = "AGENT_RESPONSE_FORMAT"  # plain (default) | xml: how agents write their answers (pipeline/agent "response_format" wins)
    AGENT_TOOL_CATEGORIES = "AGENT_TOOL_CATEGORIES"  # Agents see tool categories and open them with open_tools (false = all tools always listed)

    VOICE_ENABLED = "VOICE_ENABLED"
    VOICE_FILE = "VOICE_FILE"
    # Voice input (`ai voice`): wake word with jarvis-wake, speech to text with a jarvis-stt service
    VOICE_INPUT_URL = "VOICE_INPUT_URL"            # jarvis-stt address (default http://127.0.0.1:8178)
    VOICE_INPUT_TOKEN = "VOICE_INPUT_TOKEN"        # Bearer token when jarvis-stt runs with --token
    VOICE_INPUT_LANGUAGE = "VOICE_INPUT_LANGUAGE"  # pt (default), en, ... or auto (detects; slower, loads two models)
    VOICE_INPUT_PROMPT = "VOICE_INPUT_PROMPT"      # Short Whisper hint for names (default "Jarvis, abre o terminal."; "" = none)
    WAKE_MODEL = "WAKE_MODEL"                      # Wake word model name or .onnx path (default hey_jarvis_v0.1)
    WAKE_THRESHOLD = "WAKE_THRESHOLD"              # Wake word score that counts as a detection, 0..1 (default 0.5)
    WAKE_FOLLOW_UP_SECONDS = "WAKE_FOLLOW_UP_SECONDS"  # After an answer, listen this long without the wake word (default 8; 0 = off)
    WAKE_BEEP = "WAKE_BEEP"                        # Beep on wake and at the end of recording (default true)
    WAKE_TARGET = "WAKE_TARGET"                    # Where what you say goes: chat (default) or router (chat/agent)
    VECTOR_MEMORY_ENABLED = "VECTOR_MEMORY_ENABLED"
    # Built-in tool modules (enabled when the key is absent)
    TOOLS_FILESYSTEM_ENABLED = "TOOLS_FILESYSTEM_ENABLED"
    TOOLS_SEARCH_ENABLED = "TOOLS_SEARCH_ENABLED"
    TOOLS_SHELL_ENABLED = "TOOLS_SHELL_ENABLED"
    TOOLS_WEB_ENABLED = "TOOLS_WEB_ENABLED"
    TOOLS_NOTIFY_ENABLED = "TOOLS_NOTIFY_ENABLED"
    VECTOR_DB_PATH = "VECTOR_DB_PATH"
    VECTOR_EMBEDDING_URL = "VECTOR_EMBEDDING_URL"  # Brain Server that computes embeddings (default SERVER_RELAY_URL; "local" = this machine)
    VECTOR_RECENCY_WEIGHT = "VECTOR_RECENCY_WEIGHT"
    VECTOR_IMPORTANCE_WEIGHT = "VECTOR_IMPORTANCE_WEIGHT"
    VECTOR_RELEVANCE_WEIGHT = "VECTOR_RELEVANCE_WEIGHT"
    DEFAULTS_MIGRATION = "DEFAULTS_MIGRATION"      # Last one-time config migration applied (internal)
    LTM_SCOPE = "LTM_SCOPE"                        # project (default) | session | global: which memory a run reads/writes
    LTM_LLM_IMPORTANCE = "LTM_LLM_IMPORTANCE"      # Ask the LLM to rate each memory (slow); default: by memory type
    LTM_INJECT_TOP_K = "LTM_INJECT_TOP_K"          # Memories injected into the agent payload per step (0 = off)
    LTM_MIN_RELEVANCE = "LTM_MIN_RELEVANCE"        # Minimum similarity for an injected memory
    LTM_EXPIRE_DAYS = "LTM_EXPIRE_DAYS"            # {kind: days} a memory lives without being recalled (0 = forever), over the defaults
    LTM_AUTO_REFLECT_MIN = "LTM_AUTO_REFLECT_MIN"  # New memories that trigger a reflection when a run ends (0 = off)
    KNOWLEDGE_ENABLED = "KNOWLEDGE_ENABLED"        # Knowledge module (on unless false)
    KNOWLEDGE_SOURCES = "KNOWLEDGE_SOURCES"        # ["path", {"id","path","kind": auto|knowledge|docs}]; relative to the workspace
    KNOWLEDGE_SEMANTIC = "KNOWLEDGE_SEMANTIC"      # Embedding index for knowledge (default: on when the vector engine is installed)
    KNOWLEDGE_INJECT_TOP_K = "KNOWLEDGE_INJECT_TOP_K"        # Components injected into the agent payload (0 = off)
    KNOWLEDGE_INJECT_MAX_CHARS = "KNOWLEDGE_INJECT_MAX_CHARS"  # Character budget of the injected knowledge
    KNOWLEDGE_OUTPUT_DIR = "KNOWLEDGE_OUTPUT_DIR"            # Where generated knowledge goes (default <root>/knowledge/<project>)
    KNOWLEDGE_EXTENSIONS = "KNOWLEDGE_EXTENSIONS"            # Source extensions to document; unset or ["all"] = every text file
    KNOWLEDGE_AUTO_UPDATE = "KNOWLEDGE_AUTO_UPDATE"          # Regenerate knowledge of files changed in a run (default true)
    KNOWLEDGE_AUTO_UPDATE_MAX = "KNOWLEDGE_AUTO_UPDATE_MAX"  # Files regenerated per run (default 5)
    SERVER_HOST = "SERVER_HOST"    
    SERVER_PORT = "SERVER_PORT"
    SERVER_TRUSTED_NETWORKS = "SERVER_TRUSTED_NETWORKS"  # CIDRs allowed on protected routes (default LAN + Tailscale)
    SERVER_TRUST_LOCALHOST = "SERVER_TRUST_LOCALHOST"    # Browsers on the server's own machine need no pairing (default true)
    SERVER_ALLOWED_ORIGINS = "SERVER_ALLOWED_ORIGINS"    # Browser origins allowed by CORS (default localhost:4200)
    SERVER_FRONTEND_DIR = "SERVER_FRONTEND_DIR"          # Folder with a jarvis-web build; wins over the bundled one
    SERVER_FRONTEND_VERSION = "SERVER_FRONTEND_VERSION"  # Cached frontend version to serve (rollback); empty = bundled
    SERVER_WEB_LOCALES_DIR = "SERVER_WEB_LOCALES_DIR"    # Web UI catalogs (jarvis-web/public/locales); default <frontend>/locales
    SERVER_TOTP_ENABLED = "SERVER_TOTP_ENABLED"          # Require authenticator codes (off in v1; needs: ai server totp-setup)
    SERVER_TOTP_TOOLS = "SERVER_TOTP_TOOLS"              # Tools whose approval needs an authenticator code
    SERVER_RELAY_URL = "SERVER_RELAY_URL"          # Brain Server URL: --server runs agents here, inference there
    RELAY_FALLBACK_ENABLED = "RELAY_FALLBACK_ENABLED"  # Relay mode: answer with RELAY_FALLBACK_MODEL while the Brain Server is down (default false)
    RELAY_FALLBACK_MODEL = "RELAY_FALLBACK_MODEL"      # Local model config the relay falls back to (e.g. agents/gemma4-gguf)
    SERVER_AGENT_WORKDIR = "SERVER_AGENT_WORKDIR"  # Folder web agent runs work in (default ~/Ai/workspace)
    SERVER_AGENT_MAX_RUNS = "SERVER_AGENT_MAX_RUNS"  # Agent runs at the same time (default 2; they share the model)
    SERVER_IDLE_UNLOAD_MINUTES = "SERVER_IDLE_UNLOAD_MINUTES"  # Unload the model after this many idle minutes (0 = never)
    SERVER_MAX_LOADED_MODELS = "SERVER_MAX_LOADED_MODELS"  # Chat models the server keeps loaded at once (default 2; 1 = one at a time; 0 = as many as fit)
    AGENT_SHARE_SESSION = "AGENT_SHARE_SESSION"  # true (default): an `ai agent` chat is shared with the JARVIS server running here, so the web UI can watch and drive it
    USE_LOCAL_SERVER = "USE_LOCAL_SERVER"  # auto (default): local models run on a JARVIS server already running here; never: always load here
    TUI_FULLSCREEN = "TUI_FULLSCREEN"  # true (default): chat and agent use the whole terminal (alternate screen, restored on exit); false: inline

    def __str__(self) -> str:
        """Returns the string value associated with the enum member."""
        return self.value
    
    def __repr__(self) -> str:
        """Returns a developer-friendly representation of the enum member."""
        return f"ProgramSetting.{self.name}"


class ProgramConfig(Generic[T]):
    """
    Manages the application's configuration settings.

    This class handles loading configurations from user-specific JSON files,
    setting defaults, ensuring necessary directory structures exist, and
    providing a centralized way to access configuration values via ProgramSetting enums.
    """
    _current: Optional["ProgramConfig"] = None

    def __init__(self, config: Optional[dict] = None) -> None:
        """
        Initializes the configuration object.

        Args:
            config: An optional dictionary containing initial configuration values.
        """
        self.config = config if config is not None else dict()
        self.logger = logging.Logger(name="Config")

    @classmethod
    def get_current(cls) -> "ProgramConfig":
        """
        Retrieves the currently loaded configuration instance.

        Returns:
            ProgramConfig: The initialized configuration object.

        Raises:
            RuntimeError: If ProgramConfig has not been initialized via load().
        """
        if cls._current is None:
            raise RuntimeError("ProgramConfig not initialized. Call load() first.")
        return cls._current

    def load_predefined_config(self, args) -> None:
        """
        Loads the configuration, prioritizing user settings over defaults.

        It determines the user's configuration directory, copies default templates
        if necessary, loads existing user settings, and sets up required paths.

        Args:
            args: An object containing command-line arguments, expected to have 
                  an 'overwrite_config' attribute.
        """
        default_config = {}

        default_root = os.environ.get("AI_ASSISTANT_DIRECTORY")
        if not default_root:
            default_root = os.path.join(os.path.expanduser("~"), "Ai")
        user_directory = os.path.abspath(default_root)
        os.makedirs(user_directory, exist_ok=True)
        user_config_filename = os.path.join(user_directory, "config.json")

        need_save = args.overwrite_config if hasattr(args, "overwrite_config") else False
        

        if not exists(path=user_config_filename) or need_save:
            need_save = True
            self.logger.info(
                f"Copying default config."
            )
            self.copy_templates_to_user_dir(user_directory)
        self.sync_system_templates(user_directory)

        user_config = self.__load_to_dict(user_config_filename, user_directory)
        if user_config and not need_save:
            default_config.update(user_config)

        self.config = default_config
        self.set(ProgramSetting.ROOT_DIRECTORY, user_directory)
        self.set(ProgramSetting.PRINT_MODE, "token")

        self._ensure_path(ProgramSetting.PATHS_LOGS, "logs")
        self._ensure_path(ProgramSetting.PATHS_WORKSPACES, "workspaces")
        self._ensure_path(ProgramSetting.VECTOR_DB_PATH, "databases")

        self._ensure_user_settings()
        if self._migrate_defaults():
            need_save = True

        if need_save:
            self.save(user_config_filename)

    def _migrate_defaults(self) -> bool:
        """
        One-time config migrations. Returns True when the config changed (and must be saved).

        1: VECTOR_MEMORY_ENABLED used to be written as false automatically. Long-term memory now
           loads by default when its engine is installed, so that automatic false is removed once;
           a false set after this migration disables it for real.
        """
        try:
            version = int(self.config.get(str(ProgramSetting.DEFAULTS_MIGRATION)) or 0)
        except (TypeError, ValueError):
            version = 0
        if version >= 1:
            return False
        if self.config.get(str(ProgramSetting.VECTOR_MEMORY_ENABLED)) is False:
            del self.config[str(ProgramSetting.VECTOR_MEMORY_ENABLED)]
        self.set(ProgramSetting.DEFAULTS_MIGRATION, 1)
        return True

    def _ensure_user_settings(self) -> None:
        """
        Ensures that essential user settings have default values if they are missing.
        """
        if self.get(ProgramSetting.MODEL_CONFIG_NAME) is None:
            self.set(ProgramSetting.MODEL_CONFIG_NAME, "default.json")

        if self.get(ProgramSetting.SYSTEM_PROMPT_FILE) is None:
            self.set(ProgramSetting.SYSTEM_PROMPT_FILE, "default")

        if self.get(ProgramSetting.VOICE_ENABLED) is None:
            self.set(ProgramSetting.VOICE_ENABLED, False)

        if self.get(ProgramSetting.AGENT_THOUGHT) is None:
            self.set(ProgramSetting.AGENT_THOUGHT, False)
        
        if self.get(ProgramSetting.HIL_TOOLS) is None:
            self.set(ProgramSetting.HIL_TOOLS, ["execute_command", "write_file", "patch_file", "delete_file"])

    def add_missing_to_file(self, values: dict) -> list:
        """
        Writes the keys of ``values`` that ``<root>/config.json`` does not have yet, with their
        value, and leaves every other key of the file as it is. Only the file's own content is
        rewritten, never this in-memory config (it may hold CLI overrides such as --model).

        Returns:
            The keys that were added (empty when the file had them all or cannot be written).
        """
        root = self.get(ProgramSetting.ROOT_DIRECTORY)
        filename = os.path.join(root, "config.json") if root else None
        if not filename or not os.path.isfile(filename):
            return []
        try:
            with open(filename, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return []
            values = {str(k): v for k, v in values.items()}
            added = [k for k in values if k not in data]
            if not added:
                return []
            for key in added:
                data[key] = values[key]
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            return added
        except Exception as e:
            self.logger.error(f"Could not add {', '.join(map(str, values))} to {filename}: {e}")
            return []

    def update_file(self, values: dict) -> bool:
        """
        Writes ``values`` into ``<root>/config.json`` (added or replaced) and leaves every other key
        of the file as it is. The in-memory config is not touched: callers ``set`` it themselves.

        Returns:
            True when the file was written.
        """
        root = self.get(ProgramSetting.ROOT_DIRECTORY)
        filename = os.path.join(root, "config.json") if root else None
        if not filename or not os.path.isfile(filename):
            return False
        try:
            with open(filename, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return False
            data.update({str(k): v for k, v in values.items()})
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            return True
        except Exception as e:
            self.logger.error(f"Could not write {', '.join(map(str, values))} to {filename}: {e}")
            return False

    def save(self, filename: str) -> None:
        """
        Saves the current configuration dictionary to the specified JSON file.

        Args:
            filename: The full path to the configuration file to save to.
        """
        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=4)
            self.logger.info(f"Configuration saved to {filename}")
        except Exception as e:
            self.logger.error(f"Error saving configuration: {e}")
    
    def copy_skip_existing(self, src: str, dst: str, *, follow_symlinks: bool = True) -> str:
        """
        Copies a file from source to destination, skipping the copy if the destination already exists.

        Args:
            src: The source file path.
            dst: The destination file path.
            follow_symlinks: Whether to follow symbolic links during the copy.

        Returns:
            str: The destination path.
        """
        if os.path.exists(dst):
            return dst
        return shutil.copy2(src, dst, follow_symlinks=follow_symlinks)

    
    @staticmethod
    def _runtime_dirs_ignore(templates_root: str):
        """copytree ``ignore`` callable that skips RUNTIME_TEMPLATE_DIRS (relative to the templates root)."""
        root = os.path.abspath(templates_root)

        def ignore(directory: str, names):
            rel = os.path.relpath(os.path.abspath(directory), root).replace(os.sep, "/")
            prefix = "" if rel == "." else rel + "/"
            return {n for n in names if prefix + n in RUNTIME_TEMPLATE_DIRS}

        return ignore

    def copy_templates_to_user_dir(self, user_dir: Optional[str] = None) -> None:
        """
        Copies template directories and files from the application's asset folder
        to the user's configuration directory.

        Args:
            user_dir: The target directory where templates should be copied.
        """
        if user_dir is None:
            self.logger.warning("User directory not specified for template copy.")
            return

        project_root_templates_dir = self._templates_dir()

        if not os.path.exists(project_root_templates_dir):
            self.logger.warning(
                f"Source templates directory not found: {project_root_templates_dir}. Skipping template copy."
            )
            return

        self.logger.info(
            f"Copying templates from {project_root_templates_dir} to {user_dir}"
        )

        ignore = self._runtime_dirs_ignore(str(project_root_templates_dir))
        try:
            for item_name in os.listdir(project_root_templates_dir):
                if item_name in RUNTIME_TEMPLATE_DIRS:
                    continue
                src_item_path = os.path.join(project_root_templates_dir, item_name)
                dest_item_path = os.path.join(user_dir, item_name)
                
                if os.path.isdir(src_item_path):
                    shutil.copytree(src_item_path, dest_item_path, dirs_exist_ok=True,copy_function=self.copy_skip_existing, ignore=ignore)
                    
                elif os.path.isfile(src_item_path) and not os.path.exists(dest_item_path):
                    shutil.copy2(src_item_path, dest_item_path)

            self.logger.info("Templates copied successfully.")
        except Exception as e:
            self.logger.error(f"Error copying templates: {e}")

    @staticmethod
    def _templates_dir() -> pathlib.Path:
        """
        Returns the absolute path to the application's source templates directory.
        """
        return (pathlib.Path(dirname(__file__)) / ".." / ".." / "assets" / "templates").resolve()

    def sync_system_templates(self, user_dir: str) -> None:
        """
        Updates ``<root>/system`` with the shipped templates (see ``ai.template_sync``).
        Hand-edited files are backed up first; ``user/`` is never touched.

        Args:
            user_dir: The root directory of the user configuration.
        """
        from ai.template_sync import sync_system_templates

        def skip(rel: str) -> bool:
            return "system/" + rel in RUNTIME_TEMPLATE_DIRS

        try:
            sync_system_templates(str(self._templates_dir() / "system"),
                                  os.path.join(user_dir, "system"), skip=skip)
        except Exception as e:
            self.logger.error(f"Error updating system templates: {e}")

    def _ensure_path(self, setting: ProgramSetting, subfolder: str) -> None:
        """
        Ensures a specific path exists within the root directory and sets the corresponding
        configuration setting if it is currently unset.

        Args:
            setting: The ProgramSetting enum key to update (e.g., PATHS_LOGS).
            subfolder: The name of the subdirectory to create (e.g., "logs").
        """
        if not self.get(setting):
            root = self.get(ProgramSetting.ROOT_DIRECTORY)
            self.set(setting, os.path.join(root, subfolder))

    def __load_to_dict(self, filename: str, root_dir: Optional[str] = None) -> Optional[dict]:
        """
        Loads configuration data from a JSON file.

        It handles potential placeholders like <root_dir> within the file content.

        Args:
            filename: The path to the JSON configuration file.
            root_dir: An optional directory path to substitute for <root_dir> placeholders.

        Returns:
            Optional[dict]: The loaded configuration dictionary, or None if loading fails.
        """
        if not exists(filename):
            return None
        try:
            with open(filename, "r", encoding="utf-8") as f:
                content = f.read().replace("<root_dir>", root_dir or dirname(__file__))
                return json.loads(content)
        except:
            return None

    @overload
    def get(self, key: ProgramSetting) -> Any: ...

    @overload
    def get(self, key: ProgramSetting, default: T) -> T: ...

    def get(self, key: ProgramSetting, default: Any = None) -> Any:
        """
        Retrieves a configuration value based on the provided ProgramSetting key.

        Args:
            key: The ProgramSetting enum identifying the configuration item.
            default: The value to return if the key is not found in the configuration.

        Returns:
            Any: The stored configuration value or the provided default.
        """
        return self.config.get(str(key), default)

    def set(self, key: ProgramSetting, value: Any) -> None:
        """
        Sets or updates a configuration value in the internal configuration dictionary.

        Args:
            key: The ProgramSetting enum identifying the configuration item.
            value: The new value to assign to the setting.
        """
        self.config[str(key)] = value

    @classmethod
    def load(cls, args=None) -> "ProgramConfig":
        """
        The primary entry point for configuration loading.

        Initializes a ProgramConfig instance, loads defaults and user settings,
        and sets the instance as the current global configuration.

        Args:
            args: Optional arguments object used to determine if configuration should be overwritten.

        Returns:
            ProgramConfig: The fully loaded and initialized configuration object.
        """
        config = cls()
        config.load_predefined_config(args)
        cls._current = config
        return config