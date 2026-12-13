"""Use a JARVIS server already running on this machine instead of loading a second copy of a model.

When the chat, an agent or the knowledge commands need a local model (gguf, causal_lm,
seq2seq_lm), LocalServerFinder looks in the process registry for a running ``ai server``, asks it
(``/api/health``, ``/api/v1/model-configs``) what it has, and when it can serve the model returns a
``jarvis`` client config for it. Otherwise the model loads here as before.

Policy, per server:

* It already has this model loaded (same config key, or a config for the same model file) and is
  idle or only answering chats: use it with its model.
* It has no model, or another model and is idle: use it and let it switch (``on_busy=wait``),
  when it knows this config.
* It is busy with another model, or running an agent (it refuses chats meanwhile): load here.

USE_LOCAL_SERVER (``auto``, the default, or ``never``) and the ``--local`` flag turn it off.
"""

import copy
import os
import time
from dataclasses import dataclass
from typing import Callable, List, Optional

import ai.functions as func
from ai.services.process_manager import ProcessManager

SERVER_ENGINES = ("gguf", "causal_lm", "seq2seq_lm")  # engines worth sharing: they hold the GPU
SESSION_FOLDER = "cli"     # where the server keeps the history of requests from this machine's CLI
PROBE_TIMEOUT = 1.5        # seconds for each server question; a slow answer means "load here"
AUTO, NEVER = "auto", "never"


def model_key(name: Optional[str]) -> str:
    """A model config's identity: its path under the models folder, lowercased, without .json."""
    key = (name or "default").strip().replace("\\", "/").lower()
    return (key[:-len(".json")] if key.endswith(".json") else key) or "default"


def server_mode(config) -> str:
    """USE_LOCAL_SERVER as ``auto`` or ``never`` (false/off/no/0 read as never)."""
    from ai.config import ProgramSetting
    value = config.get(ProgramSetting.USE_LOCAL_SERVER) if config is not None else None
    if value is None:
        return AUTO
    if value is False or str(value).strip().lower() in ("never", "false", "off", "no", "0"):
        return NEVER
    if value is True or str(value).strip().lower() in ("auto", "true", "on", "yes", "1", ""):
        return AUTO
    func.error(f"Invalid USE_LOCAL_SERVER '{value}'; use 'auto' or 'never'. Using 'auto'.")
    return AUTO


def is_server_engine(model_config: dict) -> bool:
    """Checks if the model configuration uses an engine capable of being shared across servers."""
    return str(model_config.get("model_type", "")).lower() in SERVER_ENGINES


def same_model(key: str, model_config: dict, server_key: str,
               find_config: Callable[[str], Optional[dict]]) -> bool:
    """
    Determines if the model represented by `model_config` is the same as the one
    the server holds, identified by `server_key`.

    Args:
        key: The canonical key of the model being checked.
        model_config: The local configuration dictionary for the model.
        server_key: The key the server reports having loaded.
        find_config: A callable to retrieve the full config for the server_key.

    Returns:
        True if the models are considered the same, False otherwise.
    """
    if not server_key:
        return False
    if model_key(server_key) == key:
        return True
    other = find_config(server_key) or {}
    mine, theirs = model_config.get("model_properties", {}), other.get("model_properties", {})
    return (other.get("model_type") == model_config.get("model_type")
            and bool(mine.get("gguf_filename")) and mine.get("gguf_filename") == theirs.get("gguf_filename")
            and mine.get("model_repo_id") == theirs.get("model_repo_id"))


def activity_state(activity: Optional[str]) -> str:
    """
    Interprets the server's activity string to determine its current operational state.

    Args:
        activity: The string reported by the server regarding its current activity.

    Returns:
        A string: "idle", "chats", or "busy".
    """
    text = str(activity or "").strip()
    if text.startswith("idle"):
        return "idle"
    if text.startswith("busy:") and "agent" not in text:
        return "chats"
    return "busy"


def local_token_path(pid, pid_directory: Optional[str] = None) -> str:
    """
    Constructs the full file path where the local authentication token for a given server PID is stored.

    Args:
        pid: The process ID of the server.
        pid_directory: Optional directory where PIDs are managed. Defaults to the system's PID directory.

    Returns:
        The absolute path to the token file.
    """
    if pid_directory is None:
        from ai.services.directory_manager import DirectoryManager
        pid_directory = DirectoryManager().get_pid_directory()
    return os.path.join(pid_directory, f"{pid}.token")


def read_local_token(server: dict, pid_directory: Optional[str] = None) -> Optional[str]:
    """
    Reads the local authentication token associated with a registered server.

    Args:
        server: The server registry entry containing the PID.
        pid_directory: Optional directory for token storage.

    Returns:
        The token string, or None if the file cannot be read or does not exist.
    """
    try:
        with open(local_token_path(server.get("pid"), pid_directory), encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def remove_stale_tokens(pid_directory: str) -> None:
    """
    Scans the PID directory and deletes token files belonging to processes that are no longer running.
    This cleans up tokens left behind by crashed servers.

    Args:
        pid_directory: The directory containing the PID token files.
    """
    try:
        names = os.listdir(pid_directory)
    except OSError:
        return
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext == ".token" and stem.isdigit() and not ProcessManager.is_process_running(int(stem)):
            try:
                os.remove(os.path.join(pid_directory, name))
            except OSError:
                pass


_SESSION_ID: Optional[str] = None


def session_id() -> str:
    """
    Generates a unique session identifier for the current CLI process.

    Returns:
        A unique string identifying the current CLI session.
    """
    global _SESSION_ID
    if _SESSION_ID is None:
        _SESSION_ID = f"cli-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    return _SESSION_ID


def client_config(server: dict, server_model: str, model_config: dict, on_busy: Optional[str] = None,
                  entry: Optional[dict] = None) -> dict:
    """
    Generates a JARVIS client configuration dictionary that directs inference to a remote server.

    Args:
        server: The registry entry containing the server's endpoint.
        server_model: The config key the server is using for the model.
        model_config: The local configuration dictionary, used to retain sampling/display properties.
        on_busy: Specifies the behavior if the server is busy (e.g., "wait").
        entry: The server's specific listing of the model's capabilities (e.g., n_ctx, vision).

    Returns:
        A dictionary formatted as a JARVIS client configuration.
    """
    properties = copy.deepcopy(model_config.get("model_properties", {}))
    properties.update(base_url=server["endpoint"], server_model=server_model,
                      session_folder=SESSION_FOLDER, session_id=session_id())
    if on_busy:
        properties["on_busy"] = on_busy
    if entry:
        properties["vision"] = bool(entry.get("vision"))
        for name in ("n_ctx", "max_new_tokens"):
            if entry.get(name):
                properties[name] = entry[name]
    return {"model_name": model_config.get("model_name", server_model),
            "model_type": "jarvis", "model_properties": properties}


@dataclass
class ServerRoute:
    """
    Represents a viable path to run a model, detailing which server, which model,
    and the necessary switching behavior.
    """
    server: dict
    server_model: str
    on_busy: Optional[str]
    switch: bool          # True if the server needs to load the model for this request.
    entry: Optional[dict] = None


class LocalServerFinder:
    """
    Locates and assesses running JARVIS servers on the local machine that can serve a specific model.

    This class abstracts the logic of querying local processes and remote APIs to decide
    whether to use a local model load or delegate to a running server.
    """

    def __init__(self, instances: Optional[Callable[[], List[dict]]] = None,
                 fetch: Optional[Callable[[str, str], object]] = None,
                 find_config: Optional[Callable[[str], Optional[dict]]] = None):
        """
        Initializes the finder with specific implementations for instance discovery,
        API fetching, and local config lookup.

        Args:
            instances: A callable that retrieves a list of all running JARVIS instances.
            fetch: A callable that performs an HTTP GET request to a server endpoint.
            find_config: A callable that loads a local model configuration dictionary by its key.
        """
        self.instances = instances or self._registry_instances
        self.fetch = fetch or self._http_get
        self.find_config = find_config or self._find_config

    @staticmethod
    def _registry_instances() -> List[dict]:
        """Retrieves a list of all registered JARVIS instances via the process manager."""
        from ai.services.directory_manager import DirectoryManager
        return ProcessManager.list_instances(DirectoryManager().get_pid_directory())

    @staticmethod
    def _http_get(endpoint: str, path: str):
        """Performs an HTTP GET request to a specified server endpoint and path."""
        import httpx
        response = httpx.get(f"{endpoint.rstrip('/')}{path}", timeout=PROBE_TIMEOUT)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _find_config(key: str) -> Optional[dict]:
        """
        Loads a local model configuration dictionary based on its canonical key.

        Args:
            key: The model key (e.g., "llama-2-7b").

        Returns:
            The configuration dictionary if found, otherwise None.
        """
        from ai.services.engine_manager import EngineManager
        from ai.services.model_orchestrator import ModelOrchestrator
        path = ModelOrchestrator.find_config_file(key)
        try:
            return EngineManager.load_config(path) if path else None
        except Exception:
            return None

    def servers(self) -> List[dict]:
        """
        Returns a list of all running JARVIS servers on this machine, excluding the current process.

        Returns:
            A list of server registry dictionaries.
        """
        me = str(os.getpid())
        try:
            instances = self.instances()
        except Exception as e:
            func.debug(f"LocalServerFinder: cannot read the process registry: {e}")
            return []
        if any(i.get("pid") == me and i.get("mode") == "server" for i in instances):
            return []
        return [i for i in instances if i.get("mode") == "server" and i.get("endpoint") and i.get("pid") != me]

    def _entry(self, server: dict, key: str) -> Optional[dict]:
        """
        Fetches the server's specific listing for a given model key from its API.

        Args:
            server: The server registry entry.
            key: The model key to query.

        Returns:
            The model configuration entry from the server, or None if fetching fails or the model isn't listed.
        """
        try:
            listing = self.fetch(server["endpoint"], "/api/v1/model-configs")
        except Exception as e:
            func.debug(f"LocalServerFinder: {server['endpoint']} model list failed: {e}")
            return None
        if not isinstance(listing, list):
            return None
        return next((c for c in listing if isinstance(c, dict) and model_key(c.get("key")) == key), None)

    @staticmethod
    def loaded_models(health: dict) -> List[str]:
        """
        Extracts a list of model keys currently loaded by a server from its health endpoint.

        Args:
            health: The dictionary response from the server's /api/health endpoint.

        Returns:
            A list of canonical model keys currently loaded.
        """
        if not health.get("loaded"):
            return []
        models = health.get("models")
        if isinstance(models, list):
            return [model_key(m) for m in models if m]
        return [model_key(health["model"])] if health.get("model") else []

    def route(self, config_name: Optional[str], model_config: dict) -> Optional[ServerRoute]:
        """
        Determines the optimal server route for running the given model configuration.

        It checks servers in order to find one that is idle and has the model, or one
        that can switch to run the model if it's idle.

        Args:
            config_name: The name associated with the model configuration.
            model_config: The full configuration dictionary for the model.

        Returns:
            A ServerRoute object if a suitable server is found, otherwise None (indicating the model should load locally).
        """
        if not is_server_engine(model_config):
            return None
        key = model_key(config_name)
        for server in self.servers():
            try:
                health = self.fetch(server["endpoint"], "/api/health")
            except Exception as e:
                func.debug(f"LocalServerFinder: {server['endpoint']} is not answering: {e}")
                continue
            if not isinstance(health, dict) or health.get("relay"):
                continue  # a relay sends inference elsewhere: not this machine's GPU
            state = activity_state(server.get("activity"))
            available = {model_key(k) for k in health.get("available") or []}

            current = next((loaded for loaded in self.loaded_models(health)
                            if same_model(key, model_config, loaded, self.find_config)), "")
            if current:
                if state == "busy":
                    continue
                return ServerRoute(server, current, None, switch=False, entry=self._entry(server, current))
            if state != "idle" or key not in available:
                continue
            return ServerRoute(server, key, "wait", switch=True, entry=self._entry(server, key))
        return None

    def describe(self, route: ServerRoute) -> str:
        """
        Generates a human-readable description of the chosen server route.

        Args:
            route: The ServerRoute object detailing the chosen path.

        Returns:
            A descriptive string.
        """
        where = f"the JARVIS server at {route.server['endpoint']}"
        if route.switch:
            return f"Using {where}: it loads {route.server_model}."
        return f"Using {where} ({route.server_model})."