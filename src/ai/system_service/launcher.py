"""
Manages the launch configuration for the AI service. This module defines how the core
AI process is started, handling environment setup, interpreter selection, and
command construction for both service execution and standalone server mode.
"""
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

# Copied into the service definition when set at install time (paths and GPU settings).
ENV_PASSTHROUGH = (
    "PATH", "LD_LIBRARY_PATH", "CUDA_HOME", "CUDA_PATH", "CUDA_VISIBLE_DEVICES",
    "HF_HOME", "HF_HUB_CACHE", "XDG_CACHE_HOME", "OLLAMA_HOST", "AI_ENGINE_STATUS_FILE",
)

# Credentials and endpoints: never copied. ``install`` points at the env file instead.
ENV_FILE_VARS = (
    "GEMINI_API_KEY", "AI_API_KEY", "AI_API_BASE_URL", "AI_AZURE_ENDPOINT", "AI_API_VERSION",
    "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT", "HF_TOKEN", "OPENAI_API_KEY",
)

# Set by ``ai service run`` itself (both platforms).
RUNTIME_ENV = {"TQDM_DISABLE": "1", "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "JARVIS_SERVICE": "1"}


@dataclass
class Launch:
    """
    Represents a complete launch configuration for the AI service.

    Attributes:
        executable: The primary executable to run.
        arguments: A list of arguments passed to the executable.
        working_dir: The directory from which the command should be executed.
        root: Optional path to the AI_ASSISTANT_DIRECTORY set at installation time.
        environment: A dictionary of environment variables to pass to the process.
    """
    executable: str
    arguments: List[str]
    working_dir: str
    root: Optional[str] = None                     # AI_ASSISTANT_DIRECTORY at install time, if set
    environment: Dict[str, str] = field(default_factory=dict)

    @property
    def command(self) -> List[str]:
        """
        Constructs the full command list from the executable and arguments.

        Returns:
            List[str]: The complete command to execute.
        """
        return [self.executable, *self.arguments]


def main_script() -> str:
    """
    Determines the absolute path to the main entry point script (ai/main.py)
    within the current installation structure.

    Returns:
        str: The absolute path to main.py.
    """
    return str(Path(__file__).resolve().parent.parent / "main.py")


def is_frozen() -> bool:
    """
    Checks if the current Python interpreter is running from a frozen executable
    (e.g., built with PyInstaller).

    Returns:
        bool: True if the interpreter is frozen, False otherwise.
    """
    return bool(getattr(sys, "frozen", False))


def interpreter(windowless: bool = False, platform: str = sys.platform) -> str:
    """
    Returns the path to the Python interpreter used for this run.

    If running on Windows and windowless mode is requested, it attempts to use
    'pythonw.exe' to prevent a console window from opening.

    Args:
        windowless: If True, attempts to use a windowless executable on Windows.
        platform: The operating system platform (e.g., 'linux', 'win32').

    Returns:
        str: The path to the appropriate Python executable.
    """
    exe = sys.executable
    if windowless and platform == "win32" and not is_frozen():
        candidate = Path(exe).with_name("pythonw.exe")
        if candidate.is_file():
            return str(candidate)
    return exe


def base_command(windowless: bool = False, platform: str = sys.platform) -> List[str]:
    """
    Generates the base command list required to start the JARVIS process.

    This command includes the interpreter and necessary flags (like faulthandler)
    to ensure proper execution, whether the script is frozen or not.

    Args:
        windowless: If True, configures the command for windowless execution.
        platform: The operating system platform.

    Returns:
        List[str]: The base command list.
    """
    if is_frozen():
        return [sys.executable]
    return [interpreter(windowless, platform), "-X", "faulthandler", main_script()]


def service_launch(root: Optional[str] = None, platform: str = sys.platform,
                   environ: Optional[Dict[str, str]] = None) -> Launch:
    """
    Creates a Launch object defining how the service should be run.

    This function constructs the command and environment variables necessary
    for the service runner to execute the AI process.

    Args:
        root: Optional root directory for the service. Defaults to AI_ASSISTANT_DIRECTORY
              from the environment if not provided.
        platform: The operating system platform.
        environ: Optional dictionary of environment variables to use; defaults to os.environ.

    Returns:
        Launch: A fully configured Launch object.
    """
    environ = os.environ if environ is None else environ
    root = root if root is not None else environ.get("AI_ASSISTANT_DIRECTORY")
    command = base_command(windowless=True, platform=platform) + ["service", "run"]
    if root:
        root = os.path.abspath(os.path.expanduser(root))
        command += ["--root", root]
    env = {key: environ[key] for key in ENV_PASSTHROUGH if environ.get(key)}
    return Launch(executable=command[0], arguments=command[1:], working_dir=str(Path.home()),
                  root=root, environment=env)


def server_command(platform: str = sys.platform) -> List[str]:
    """
    Generates the command list to start the AI server in standby mode.

    This command is intended for supervisors (like Windows services) and starts
    the server without loading a model initially.

    Args:
        platform: The operating system platform.

    Returns:
        List[str]: The command list for starting the server.
    """
    return base_command(windowless=False, platform=platform) + ["server"]


def missing_env_vars(environ: Optional[Dict[str, str]] = None) -> List[str]:
    """
    Identifies which critical credential environment variables are present in the
    current shell environment but are not automatically inherited by the service.

    Args:
        environ: Optional dictionary of environment variables to check; defaults to os.environ.

    Returns:
        List[str]: A list of environment variable names that are set in the shell.
    """
    environ = os.environ if environ is None else environ
    return [key for key in ENV_FILE_VARS if environ.get(key)]