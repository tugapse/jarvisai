"""
What the service runs: ``ai service run`` with this interpreter (or the frozen ``ai.exe``).

The service never gets ``--model``: the Brain Server starts in standby and loads a model on the
first request that asks for one (and unloads it after SERVER_IDLE_UNLOAD_MINUTES).

A service starts without a shell, a venv or the user's environment, so the command is absolute:
the interpreter of this run plus the path of ``ai/main.py`` (which puts ``src/`` on ``sys.path`` by
itself, so no PYTHONPATH is needed for a source checkout).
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
    executable: str
    arguments: List[str]
    working_dir: str
    root: Optional[str] = None                     # AI_ASSISTANT_DIRECTORY at install time, if set
    environment: Dict[str, str] = field(default_factory=dict)

    @property
    def command(self) -> List[str]:
        return [self.executable, *self.arguments]


def main_script() -> str:
    """``ai/main.py`` of this installation (source checkout or site-packages)."""
    return str(Path(__file__).resolve().parent.parent / "main.py")


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def interpreter(windowless: bool = False, platform: str = sys.platform) -> str:
    """
    This run's Python. ``windowless`` on Windows prefers ``pythonw.exe`` next to it, so the
    supervisor opens no console window at logon.
    """
    exe = sys.executable
    if windowless and platform == "win32" and not is_frozen():
        candidate = Path(exe).with_name("pythonw.exe")
        if candidate.is_file():
            return str(candidate)
    return exe


def base_command(windowless: bool = False, platform: str = sys.platform) -> List[str]:
    """The command that starts JARVIS here, before any sub-command."""
    if is_frozen():
        return [sys.executable]
    return [interpreter(windowless, platform), "-X", "faulthandler", main_script()]


def service_launch(root: Optional[str] = None, platform: str = sys.platform,
                   environ: Optional[Dict[str, str]] = None) -> Launch:
    """The launch the service definition records: ``<jarvis> service run [--root DIR]``."""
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
    """What the Windows supervisor starts (and restarts): a plain ``ai server``, no model."""
    return base_command(windowless=False, platform=platform) + ["server"]


def missing_env_vars(environ: Optional[Dict[str, str]] = None) -> List[str]:
    """Credential variables set in this shell, which the service won't inherit by itself."""
    environ = os.environ if environ is None else environ
    return [key for key in ENV_FILE_VARS if environ.get(key)]
