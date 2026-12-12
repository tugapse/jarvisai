import os
import threading
import time
import weakref
from typing import Any, Callable, Dict, List, Optional, Tuple
import ai.functions as func
from ai.config import ProgramConfig, ProgramSetting
from ai.core.llms.load_errors import GpuMemoryError
from ai.services.history_manager import HistoryManager
from ai.services.model_orchestrator import ModelOrchestrator
from ai.services.engine_manager import EngineManager
from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
from ai.modules.server.model_pool import (LEASE_AGENT, LEASE_CHAT, LoadedModel, ModelPool, parse_max_models,
                                          release_memory)
from ai.services.process_manager import ProcessManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.brain_hub.{key}", **kwargs)


ON_BUSY_WAIT = "wait"    # queue the swap until the current work finishes
ON_BUSY_FAIL = "fail"    # refuse the swap (ModelBusyError)
ON_BUSY_FORCE = "force"  # cancel the current work, then swap: only on an explicit user request
ON_BUSY_POLICIES = (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE)


class ModelLease:
    """
    One use of a loaded model: a chat generation (``chat``) or an agent run (``agent``), which
    holds the model for its whole run. The model cannot be unloaded while a lease holds it.
    ``release`` is idempotent.
    """

    def __init__(self, hub: "BrainHub", client: str = "", model_id: Optional[str] = None, llm: Any = None,
                 kind: str = LEASE_CHAT):
        self._hub = hub
        self._released = False
        self.client = client      # who it works for ("think: agent: thinking"), for the activity line
        self.model_id = model_id  # the config key of the model it holds
        self.llm = llm            # that model's engine: generate with this, not orchestrator.llm
        self.kind = kind

    @property
    def released(self) -> bool:
        return self._released

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._hub._end_lease(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


class BrainHub:
    """
    Manages the core AI brain functionality, including model orchestration,
    session history management, and state control.

    This class acts as the central hub, coordinating between the LLM models
    (via ModelOrchestrator) and the persistent memory storage (via HistoryManager).

    Several chat models can stay loaded at once (SERVER_MAX_LOADED_MODELS, default 2). Each
    request holds a lease on the model it asked for; a model nothing holds is the first to be
    unloaded when a new one needs its place or its GPU memory. ``orchestrator.llm`` and
    ``current_model_id`` follow the most recently used model, for callers that know only one.
    """
    RELAY_TIMEOUT = 5.0          # seconds for the Brain Server's model list / health
    RELAY_CACHE_SECONDS = 10.0   # the remote model list is reused this long
    RELAY_SESSION_FOLDER = "relay"  # where the Brain Server keeps the history of relayed calls
    IDLE_UNLOAD_DEFAULT_MINUTES = 10  # SERVER_IDLE_UNLOAD_MINUTES when unset
    IDLE_CHECK_SECONDS = 30.0         # how often the idle unloader looks
    MAX_LOADED_MODELS_DEFAULT = 2     # SERVER_MAX_LOADED_MODELS when unset

    def __init__(self, config: ProgramConfig, relay_url: Optional[str] = None):
        """
        Initializes the BrainHub with the provided program configuration.

        Args:
            config: The global configuration object for the program.
            relay_url: Relay mode: the Brain Server URL. Its models are listed instead of the
                       local configs, and loading one creates a ``jarvis`` client to it, so agent
                       runs (tools, files, sessions) stay on this machine and only inference is remote.
        """
        self.config = config
        self.relay_url: Optional[str] = relay_url.rstrip("/") if relay_url else None
        self._relay_cache: Optional[tuple] = None  # (monotonic time, remote model configs)
        self._relay_list_failed = False  # the last Brain Server listing failed (network/HTTP)
        # Relay mode: a local model answers while the Brain Server is down, when turned on.
        self.fallback = None
        if self.relay_url:
            from ai.modules.server.relay_fallback import RelayFallback
            self.fallback = RelayFallback(config, self.relay_url)
        self.orchestrator = ModelOrchestrator(config)
        self.history_file: str = ""
        self._pool = ModelPool()        # the loaded chat models, least recently used first
        # Guards the pool and the usage counters. Engine loads run outside it (see _load_lock),
        # so the models already loaded keep serving while another one loads.
        self._lock = threading.RLock()
        # Signalled whenever a model stops being in use, loads or unloads, so waiters look again.
        self._idle = threading.Condition(self._lock)
        self._load_lock = threading.Lock()  # one engine load at a time: GPU memory is read per load
        self._loading: Dict[str, bool] = {}   # keys being loaded now; they count toward the limit
        self._evicting: Dict[str, str] = {}   # model waiting to be freed -> the model that needs it
        self._orphan_agent_runs = 0     # agent_running set while no model was loaded
        # Image generation: the image model takes the GPU instead of the LLMs, never beside them.
        self.image_engine = None        # SdCppImageEngine while an image model is loaded
        self._image_jobs = 0            # image requests loading or generating
        self._image_clients: List[str] = []  # who they generate for, for the activity line
        self.knowledge_building = False  # a knowledge build (server API) uses the model
        self._cancel_hooks: List[Callable[[List[str]], None]] = []
        self._clock = time.monotonic
        self._last_activity = self._clock()  # last change of use anywhere (the image model's idle time)
        self._published_models: Optional[str] = None
        self._idle_stop = threading.Event()
        self._idle_thread: Optional[threading.Thread] = None
        self.history = self.new_history(None, "default", None)
        

    def new_history(self, session_title: Optional[str], session_id: str, session_folder: Optional[str]) -> dict:
        """
        Initializes a fresh history structure dictionary.

        Args:
            session_title: The title for the new session.
            session_id: The unique identifier for the session.
            session_folder: The folder path where the session should be stored.

        Returns:
            A dictionary representing the initial state of the session history.
        """
        return {
            "session_id": session_id,
            "session_folder": session_folder,
            "session_title": session_title,
            "messages": [],
            "last_updated": None,
        }

    def route_memory(self, session_filepath: str, session_title: Optional[str], session_id: str, session_folder: Optional[str]):
        """
        Instructs the History Manager to hot-swap the active JSON file.

        This method changes the active session context, loading data from the
        specified file path.

        Args:
            session_filepath: The full path to the JSON file representing the session.
            session_title: The title to assign to the session.
            session_id: The ID to assign to the session.
            session_folder: The folder path associated with the session.
        """
        self.history_file = session_filepath
        self.history = self.new_history(session_title, session_id, session_folder)
        self.load_history_from_json(session_filepath)

    def add_history_message(self, role: str, content: str, images: Optional[list] = None):
            """
            Convenience method to add messages to the history from the API endpoints.

            Updates the history in memory and immediately saves the updated state
            to the active JSON file.

            Args:
                role: The role of the message (e.g., 'user', 'assistant').
                content: The textual content of the message.
            """
            message = {"role": role, "content": content}
            if images:
                message["images"] = images
            self.history["messages"].append(message)
            self.history["last_updated"] = self.get_timestamp()
            self.save_history_to_json(self.history_file)


    def load_history_from_json(self, filepath: str):
        """
        Loads a specific JSON file into the current history state.

        Handles file existence checks, JSON decoding errors, and structural validation.

        Args:
            filepath: The path to the JSON file to load.
        """
        if os.path.exists(filepath):
            import json
            try:
                with open(filepath, "r") as f:
                    loaded_data = json.load(f)
                    
                    # Validate if loaded_data is a dictionary and has the 'messages' key
                    if isinstance(loaded_data, dict) and "messages" in loaded_data and isinstance(loaded_data["messages"], list):
                        self.history = loaded_data
                        func.debug(f"BrainHub: Memory loaded from {filepath}")
                    else:
                        func.log(
                            f"BrainHub: Invalid session file format at {filepath}. Starting fresh.",
                            level="WARN",
                        )
                        self.history["messages"] = [] # Clear messages
                        self.history["last_updated"] = None # Reset last updated timestamp
            except json.JSONDecodeError:
                func.error(_t("error.corrupted_session_file", filepath=filepath))
                self.history["messages"] = [] # Clear messages
                self.history["last_updated"] = None # Reset last updated timestamp
        else:
            # Normal for a new session.
            func.debug(f"BrainHub: No session found at {filepath}. Starting fresh.")
            self.history["messages"] = [] # Clear messages
            self.history["last_updated"] = None # Reset last updated timestamp

    def save_history_to_json(self, filepath: str):
        """
        Saves the current in-memory history state to the specified JSON file.

        Args:
            filepath: The path where the history should be saved.
        """
        import json

        with open(filepath, "w") as f:
            json.dump(self.history, f, indent=4)
        func.debug(f"BrainHub: Memory saved to {filepath}")

   

    def get_timestamp(self) -> str:
        """
        Generates a standardized ISO format timestamp string for history entries.

        Returns:
            A string representing the current time in ISO format.
        """
        from datetime import datetime

        return datetime.now().isoformat()

    @staticmethod
    def model_key(name: Optional[str]) -> str:
        """
        The single identity of a model on the server: its config path under the models folder,
        lowercased, without ``.json`` ("small", "agents/lite").
        """
        key = (name or "default").strip().replace("\\", "/").lower()
        if key.endswith(".json"):
            key = key[:-len(".json")]
        return key or "default"

    # --- usage tracking -------------------------------------------------------------------

    SWAP_WAIT_TIMEOUT = 300.0   # seconds a "wait" swap waits for the current work
    FORCE_STOP_TIMEOUT = 30.0   # seconds a "force" swap waits for cancelled work to stop

    @property
    def current_model_id(self) -> Optional[str]:
        """The most recently used loaded model, or None."""
        model = self._pool.mru
        return model.key if model is not None else None

    def loaded_models(self) -> List[str]:
        """The keys of the loaded chat models, most recently used first."""
        with self._lock:
            return self._pool.keys()

    def loaded_models_info(self) -> List[Dict[str, Any]]:
        """Each loaded chat model and what uses it, most recently used first."""
        with self._lock:
            now = self._clock()
            return [{"key": m.key, "busy": m.busy, "generations": m.generations, "agent_runs": m.agent_runs,
                     "slot": m.slot_usage(), "idle_seconds": int(m.idle_seconds(now)) if not m.busy else 0,
                     "clients": m.clients}
                    for m in reversed(list(self._pool))]

    @property
    def agent_running(self) -> bool:
        """True while web agent runs (or a knowledge build) use any loaded model."""
        return self.agent_runs > 0

    @agent_running.setter
    def agent_running(self, value: bool) -> None:
        """
        True: one more run started on the most recently used model; False: one such run ended.
        Kept for callers without a lease; ``acquire_agent`` ties a run to its own model.
        """
        with self._lock:
            mru = self._pool.mru
            if value:
                if mru is not None:
                    mru.legacy_agent_runs += 1
                    mru.last_activity = self._clock()
                else:
                    self._orphan_agent_runs += 1
            else:
                candidates = ([mru] if mru is not None else []) + list(self._pool)
                model = next((m for m in candidates if m.legacy_agent_runs), None)
                if model is not None:
                    model.legacy_agent_runs -= 1
                    model.last_activity = self._clock()
                else:
                    self._orphan_agent_runs = max(0, self._orphan_agent_runs - 1)
            self._idle.notify_all()
            self._publish_activity()

    @property
    def agent_runs(self) -> int:
        """How many web agent runs use the loaded models now."""
        return sum(m.agent_runs for m in self._pool) + self._orphan_agent_runs

    @property
    def busy(self) -> bool:
        """True while any chat generation, agent run or image request uses a loaded model."""
        return self._pool.busy or self._orphan_agent_runs > 0 or self._image_jobs > 0

    def agent_running_on(self, model_id: Optional[str]) -> bool:
        """True while an agent run (or a knowledge build) holds the loaded model ``model_id``."""
        with self._lock:
            if self._orphan_agent_runs:
                return True
            model = self._pool.get(self.model_key(model_id))
            return model is not None and model.agent_runs > 0

    def model_busy(self, model_id: str) -> bool:
        """True while something holds the loaded model ``model_id``."""
        with self._lock:
            model = self._pool.get(self.model_key(model_id))
            return model is not None and model.busy

    def add_cancel_hook(self, hook: Callable[[List[str]], None]) -> None:
        """
        Registers a callable that cancels long-running work (agent runs) for a forced swap.
        It is called with the keys of the models being freed.
        """
        self._cancel_hooks.append(hook)

    def acquire(self, model_id: str, system_prompt: str, model_config_data: Optional[dict] = None,
                on_busy: str = ON_BUSY_WAIT, client: str = "") -> ModelLease:
        """
        Loads ``model_id`` (see get_brain) and takes a chat lease on it in one step, so no
        unload can slip in between. Generate with ``lease.llm``; release the lease when done.

        ``client``: who the generation is for ("think: agent: thinking"), shown in the activity line.
        """
        return self._lease(model_id, system_prompt, model_config_data, on_busy, client, LEASE_CHAT)

    def acquire_agent(self, model_id: Optional[str], on_busy: str = ON_BUSY_WAIT, client: str = "",
                      system_prompt: str = "") -> ModelLease:
        """
        Like ``acquire``, for an agent run or a knowledge build: the lease holds the model for
        the whole run, and chats on other loaded models go on meanwhile.
        """
        return self._lease(model_id, system_prompt, None, on_busy, client, LEASE_AGENT)

    def _lease(self, model_id, system_prompt, model_config_data, on_busy, client, kind) -> ModelLease:
        def take(model: LoadedModel) -> ModelLease:
            lease = ModelLease(self, client, model.key, model.llm, kind)
            model.leases.append(lease)
            return lease

        _, lease = self._ensure_loaded(model_id, system_prompt, model_config_data, on_busy, take)
        return lease

    def stop_generation_for(self, lease: ModelLease) -> bool:
        """
        Stops the generation held by ``lease`` (its client went away), so the model is free
        sooner. The engine's stop event is shared by everything using that model, so it is set
        only when this lease is the model's sole user; otherwise that generation runs to its end.

        Returns:
            True when the stop was signalled.
        """
        with self._lock:
            model = self._pool.get(lease.model_id)
            sole_user = (not lease.released and model is not None and model.generations == 1
                         and model.agent_runs == 0)
            stop_event = getattr(lease.llm, "stop_generation_event", None)
            if not sole_user or stop_event is None:
                func.debug("BrainHub: client gone, but other work shares the model; generation runs on.")
                return False
            stop_event.set()
            func.debug("BrainHub: client gone; generation stopped.")
            return True

    @staticmethod
    def release_with(owner, lease: ModelLease) -> None:
        """Releases ``lease`` when ``owner`` (e.g. a streaming generator that never ran) is collected."""
        weakref.finalize(owner, lease.release)

    def _end_lease(self, lease: ModelLease) -> None:
        with self._lock:
            model = self._pool.get(lease.model_id)
            if model is not None and lease in model.leases:
                model.leases.remove(lease)
                model.last_activity = self._clock()
            self._idle.notify_all()
            self._publish_activity()

    def slot_usage(self, model_id: Optional[str] = None) -> Optional[Dict[str, int]]:
        """
        ``{generating, queued}`` for the chat generations of ``model_id`` (default: all loaded
        models together) when their engines run one at a time, else None. Queued counts every
        open request that is not generating yet: waiting for the engine or still preparing its prompt.
        """
        with self._lock:
            models = [self._pool.get(self.model_key(model_id))] if model_id else list(self._pool)
            usages = [usage for usage in (m.slot_usage() for m in models if m is not None) if usage is not None]
        if not usages:
            return None
        return {"generating": sum(u["generating"] for u in usages), "queued": sum(u["queued"] for u in usages)}

    def describe_usage(self, model_id: Optional[str] = None) -> str:
        """What uses the loaded model ``model_id`` (default: everything), e.g. "1 chat · for think"."""
        with self._lock:
            if not model_id:
                return self._describe_usage()
            model = self._pool.get(self.model_key(model_id))
            return self._describe_usage([model] if model is not None else [])

    def _describe_usage(self, models: Optional[List[LoadedModel]] = None) -> str:
        """What uses ``models`` (default: everything, image requests included), for messages."""
        everything = models is None
        models = list(self._pool) if everything else models
        agent_runs = sum(m.agent_runs for m in models) + (self._orphan_agent_runs if everything else 0)
        generations = sum(m.generations for m in models)
        parts = []
        if agent_runs:
            parts.append(_t("label.agent_run") if agent_runs == 1 else _t("label.multiple_agent_runs", _agent_runs=agent_runs))
        if generations:
            usages = [u for u in (m.slot_usage() for m in models) if u is not None]
            if not usages or agent_runs:
                parts.append(f"{generations} chat{'s' if generations > 1 else ''}")
            else:
                generating, queued = sum(u["generating"] for u in usages), generations - sum(u["generating"] for u in usages)
                text = f"{generating} generating"
                if queued > 0:
                    text += _t("label.queued_requests", usage=queued)
                parts.append(text)
        if everything and self._image_jobs:
            parts.append(_t("label.single_image_request") if self._image_jobs == 1 else _t("label.multiple_image_requests", _image_jobs=self._image_jobs))
        text = " and ".join(parts) or "nothing"
        clients = list(dict.fromkeys([c for m in models for c in m.clients]
                                     + ([c for c in self._image_clients if c] if everything else [])))
        if clients:
            text += (" " + _t("label.activity_for_clients", clients='; '.join(clients)))
        return text

    def _publish_activity(self) -> None:
        """Mirrors the hub state into the process registry (an agent run publishes its own lines)."""
        # Every change of use (load, generation start/end, agent start/end) is activity.
        self._last_activity = self._clock()
        self._publish_models()
        if self.agent_running:
            return
        if self.busy:
            text = _t("status.busy_state", value1=self._describe_usage())
        else:
            loaded = ", ".join(self._pool.keys()) or (self.image_engine.key if self.image_engine is not None else None)
            text = f"idle ({loaded})" if loaded else "idle (no model)"
        if self._evicting:
            text += _t("status.swap_pending", _swap_target=", ".join(dict.fromkeys(self._evicting.values())))
        ProcessManager.set_state("activity", text)

    def _publish_models(self) -> None:
        """The loaded chat models in the process registry (``ai ps``), most recently used first."""
        if self.image_engine is not None and not len(self._pool):
            return  # generate_image publishes the image model once it is loaded
        label = ", ".join(self._pool.keys())
        if label != self._published_models:
            self._published_models = label
            ProcessManager.set_state("model", label)

    def _wait_until_free(self, holders: List[str], key: str, on_busy: str, in_use: Callable[[], bool],
                         cancel: Callable[[], None], usage: Callable[[], str]) -> None:
        """
        Called with the lock held when ``key`` needs what ``holders`` hold and they are in use.
        New work for the holders waits meanwhile, so they cannot stay busy forever.

        Args:
            holders: The models (or the image model) that must be freed.
            in_use: True while they are still in use.
            cancel: Stops their work (``force``).
            usage: Describes their use, for messages.

        Raises:
            ModelBusyError: ``fail``, or the wait timed out.
        """
        current = ", ".join(holders) or "unknown"
        if on_busy not in ON_BUSY_POLICIES:
            raise ValueError(_t("error.unknown_on_busy_policy", on_busy=on_busy, ON_BUSY_POLICIES=', '.join(ON_BUSY_POLICIES)))
        if on_busy == ON_BUSY_FAIL:
            raise ModelBusyError(_t("error.model_busy_not_swapping", current=current, value1=usage(), key=key))

        timeout = self.SWAP_WAIT_TIMEOUT
        if on_busy == ON_BUSY_FORCE:
            func.out(_t("warn.forced_swap_cancellation", current=current, key=key, value1=usage()), level="WARNING")
            cancel()
            timeout = self.FORCE_STOP_TIMEOUT

        func.out(_t("status.waiting_for_swap", current=current, value1=usage(), key=key))
        for holder in holders:
            self._evicting[holder] = key
        self._publish_activity()
        try:
            if not self._idle.wait_for(lambda: not in_use(), timeout=timeout):
                raise ModelBusyError(
                    _t("error.model_busy_timeout", current=current, value1=usage(), timeout=int(timeout), key=key))
        finally:
            for holder in holders:
                self._evicting.pop(holder, None)
            self._idle.notify_all()  # requests queued behind the swap re-check once we release the lock
            self._publish_activity()

    def _wait_for_models(self, models: List[LoadedModel], key: str, on_busy: str) -> None:
        """``_wait_until_free`` for loaded chat models."""
        self._wait_until_free([m.key for m in models], key, on_busy,
                              in_use=lambda: any(m.busy for m in models),
                              cancel=lambda: self._cancel_models(models),
                              usage=lambda: self._describe_usage(models))

    def _cancel_models(self, models: List[LoadedModel]) -> None:
        keys = [m.key for m in models]
        for hook in self._cancel_hooks:
            try:
                hook(keys)
            except Exception as e:
                func.error(_t("error.cancel_hook_failed", e=e))
        for model in models:
            stop_event = getattr(model.llm, "stop_generation_event", None)
            if stop_event is not None:
                stop_event.set()

    def _wait_for_images(self, key: str, on_busy: str) -> None:
        """``_wait_until_free`` for the image model's requests."""
        engine = self.image_engine
        self._wait_until_free([engine.key], key, on_busy,
                              in_use=lambda: self._image_jobs > 0,
                              cancel=engine.cancel,
                              usage=self._describe_image_usage)

    def _describe_image_usage(self) -> str:
        if self._image_jobs == 1:
            return _t("label.single_image_request")
        return _t("label.multiple_image_requests", _image_jobs=self._image_jobs)

    # --- loading --------------------------------------------------------------------------

    def max_loaded_models(self) -> int:
        """
        How many chat models stay loaded at once (SERVER_MAX_LOADED_MODELS, default 2): 1 swaps
        models as before, 0 keeps as many as fit in memory. Always 0 in relay mode: a relay's
        models are clients of the Brain Server and use no local memory.
        """
        if self.relay_url:
            return 0
        try:
            value = self.config.get(ProgramSetting.SERVER_MAX_LOADED_MODELS) if self.config is not None else None
        except Exception:
            value = None
        limit = parse_max_models(value, self.MAX_LOADED_MODELS_DEFAULT)
        if limit is None:
            func.error(_t("error.invalid_max_models_setting", value1=value, default=self.MAX_LOADED_MODELS_DEFAULT))
            return self.MAX_LOADED_MODELS_DEFAULT
        return limit

    def get_brain(self, model_id: str, system_prompt: str, model_config_data: Optional[dict] = None,
                  on_busy: str = ON_BUSY_WAIT):
        """
        Ensures the requested model is loaded and returns its engine.

        A model already loaded is used as it is; the others stay loaded. A new model loads beside
        them while there is room (SERVER_MAX_LOADED_MODELS); otherwise the least recently used
        model nothing uses is unloaded first. The config is resolved before anything is unloaded,
        so a bad model name leaves the loaded models running. A failed load leaves no half-loaded model.

        Work in progress is never interrupted unless asked: when every loaded model is in use and
        one must go, ``on_busy`` decides — ``wait`` (queue until it is free), ``fail`` (refuse) or
        ``force`` (cancel its work, then unload it).

        If the model does not fit in the free GPU memory, idle models are unloaded (least recently
        used first) and the load tried again; when nothing else is loaded it is loaded partly on the GPU.

        Args:
            model_id: The model config key (e.g. "small", "agents/lite").
            system_prompt: The system-level instruction prompt for the model.
            model_config_data: Optional full model config sent by the client; its ``model_name``
                                becomes the model identity.
            on_busy: ``wait`` (default), ``fail`` or ``force``; see above.

        Returns:
            The model's engine (BaseModel).

        Raises:
            ModelNotFoundError: No config file exists for ``model_id``.
            ModelLoadError: The config exists but the engine failed to load it.
            ModelBusyError: A model had to be freed, it is in use and ``on_busy`` refused or timed out.
        """
        model, _ = self._ensure_loaded(model_id, system_prompt, model_config_data, on_busy)
        return model.llm

    def _ensure_loaded(self, model_id, system_prompt: str, model_config_data: Optional[dict], on_busy: str,
                       on_ready: Optional[Callable[[LoadedModel], Any]] = None) -> Tuple[LoadedModel, Any]:
        """
        Loads ``model_id`` if needed (see get_brain) and calls ``on_ready`` with it under the lock,
        so a lease is taken before anything can unload the model.

        Returns:
            (the loaded model, what ``on_ready`` returned).
        """
        if model_config_data and "model_name" in model_config_data:
            model_id = model_config_data["model_name"]
        key = self.model_key(model_id)

        while True:
            with self._lock:
                # A model being freed or loaded by another request: wait for that to finish.
                while key in self._evicting or key in self._loading:
                    self._idle.wait(timeout=1.0)
                model = self._pool.get(key)
                if model is not None:
                    self._refresh(model, system_prompt, on_busy)
                    return self._ready(model, on_ready)
                config = self._resolve_config(key, model_id, model_config_data, on_busy)
                if self._make_room(key, on_busy):
                    continue  # it waited: what is loaded may have changed, look again
                self._loading[key] = True
                self._publish_activity()
            try:
                llm = self._load(key, system_prompt, config, on_busy)
            except BaseException as e:
                with self._lock:
                    self._loading.pop(key, None)
                    self._idle.notify_all()
                    self._publish_activity()
                if isinstance(e, (ModelBusyError, ModelLoadError)) or not isinstance(e, Exception):
                    raise
                raise ModelLoadError(_t("error.model_load_failed", key=key, e=e)) from e
            with self._lock:
                self._loading.pop(key, None)
                model = self._add(key, llm)
                func.out(_t("status.model_is_hot", key=key))
                return self._ready(model, on_ready)

    def _ready(self, model: LoadedModel, on_ready) -> Tuple[LoadedModel, Any]:
        """With the lock held: marks ``model`` as just used and hands it to ``on_ready``."""
        self._pool.touch(model.key, self._clock())
        result = on_ready(model) if on_ready is not None else None
        self._sync_active()
        self._idle.notify_all()
        self._publish_activity()
        return model, result

    def _refresh(self, model: LoadedModel, system_prompt: str, on_busy: str) -> None:
        llm = model.llm
        if getattr(llm, "system_prompt", None) != system_prompt:
            func.debug(f"BrainHub: Updating system prompt for loaded model '{model.key}'.")
            llm.system_prompt = system_prompt
        if self.relay_url:
            llm.on_busy = on_busy  # the Brain Server applies this request's policy

    def _resolve_config(self, key: str, model_id, model_config_data: Optional[dict], on_busy: str) -> dict:
        """
        The config to load ``key`` from, checked before anything is unloaded.

        Raises:
            ModelNotFoundError, ModelLoadError.
        """
        config_data = model_config_data
        if self.relay_url:
            config_data = self._relay_config(key, on_busy)
        elif config_data is None:
            # Try the name as sent first, so a config file with capitals is still found.
            path = (self.orchestrator.find_config_file(str(model_id or "").strip())
                    or self.orchestrator.find_config_file(key))
            if path is None:
                raise ModelNotFoundError(
                    _t("error.model_not_found", key=key, value1=', '.join(self.list_available_models()) or 'none'))
            try:
                config_data = EngineManager.load_config(path)
            except Exception as e:
                raise ModelLoadError(_t("error.invalid_model_config", path=path, e=e)) from e

        if not self.relay_url and not self.is_loadable(config_data):
            # A Jarvis config is a client of this server: loading it would call itself.
            raise ModelLoadError(_t("error.jarvis_client_config", key=key))
        return config_data

    def _make_room(self, key: str, on_busy: str) -> bool:
        """
        With the lock held: frees what ``key`` needs before it loads — the image model, a model
        loaded outside the hub, and one pool place when the limit is reached.

        Returns:
            True when it had to wait (the lock was released meanwhile): the caller looks again.
        """
        self._drop_foreign(key)
        if self.image_engine is not None:
            if self._image_jobs:
                self._wait_for_images(key, on_busy)
                return True
            self._unload_image()

        limit = self.max_loaded_models()
        while limit and len(self._pool) + len(self._loading) >= limit:
            victim = self._pool.idle_lru(exclude=self._evicting)
            if victim is None:
                victim = self._pool.busy_lru(exclude=self._evicting)
                if victim is None:  # every place is being loaded or freed by other requests
                    self._idle.wait(timeout=1.0)
                    return True
                self._wait_for_models([victim], key, on_busy)
                if victim.busy or self._pool.get(victim.key) is not victim:
                    return True  # someone else took or freed it meanwhile
            func.out(_t("status.model_swapping", current_model_id=victim.key, key=key))
            self._unload_model(victim.key)
            if key in self._pool or key in self._loading:
                return True  # another request loaded it while we waited
        return False

    def _drop_foreign(self, key: Optional[str] = None) -> None:
        """Unloads a model put in the orchestrator outside the hub (it is in no pool)."""
        llm = self.orchestrator.llm
        if llm is None or self._pool.find_llm(llm) is not None:
            return
        name = self.orchestrator.active_model_name or "unknown"
        if key:
            func.out(_t("status.model_swapping", current_model_id=name, key=key))
        self.orchestrator.adopt("", None)
        try:
            llm.unload()
        except Exception as e:
            func.error(_t("error.unload_failed", model_id=name, e=e))

    def _load(self, key: str, system_prompt: str, config: dict, on_busy: str):
        """
        Creates the engine for ``key`` (outside the hub lock; one load at a time). When the model
        does not fit in the free GPU memory, other models are unloaded and the load tried again;
        with nothing left to unload it is loaded partly on the GPU (a full GPU must not leave the
        server without a model).
        """
        with self._load_lock:
            while True:
                try:
                    return self.orchestrator.load_instance(key, system_prompt, config, gpu_fallback=False)
                except GpuMemoryError as e:
                    with self._lock:
                        freed = self._free_gpu_for(key, on_busy)
                    if not freed:
                        return self.orchestrator.load_partial(key, system_prompt, config, e)
                    release_memory()

    def _free_gpu_for(self, key: str, on_busy: str) -> bool:
        """
        With the lock held: unloads one model so ``key`` may fit, the least recently used idle one
        first; a model in use only as ``on_busy`` allows. Returns False when nothing is left to unload.
        """
        victim = self._pool.idle_lru(exclude=self._evicting)
        if victim is None:
            victim = self._pool.busy_lru(exclude=self._evicting)
            if victim is None:
                return False
            self._wait_for_models([victim], key, on_busy)
            if victim.busy or self._pool.get(victim.key) is not victim:
                return True  # freed by someone else, or taken again: try the load once more
        func.out(_t("status.gpu_full_unloading", key=key, victim=victim.key))
        self._unload_model(victim.key)
        return True

    def _add(self, key: str, llm) -> LoadedModel:
        """With the lock held: puts a freshly loaded engine in the pool."""
        now = self._clock()
        model = LoadedModel(key=key, llm=llm, loaded_at=now, last_activity=now)
        # Inference only: the chat's tool interception would cut answers at '____' / '<|'.
        llm.intercept_tools = False
        if self.fallback is not None:
            llm.fallback = self.fallback
        self._pool.add(model)
        slot = model.generation_slot()
        if slot is not None:
            slot.subscribe(self._publish_activity)  # generating / queued in ai ps
        return model

    def _sync_active(self) -> None:
        """``orchestrator.llm`` follows the most recently used model, for single-model callers."""
        mru = self._pool.mru
        if mru is None:
            if self.orchestrator.llm is not None:
                self.orchestrator.adopt("", None)
        elif self.orchestrator.llm is not mru.llm:
            self.orchestrator.adopt(mru.key, mru.llm)

    def _unload_model(self, key: str) -> Optional[str]:
        """
        With the lock held: frees one loaded model. The pool forgets it even if the engine's unload
        fails, so the next request always starts from a known state. Returns its key, or None.
        """
        model = self._pool.remove(key)
        if model is None:
            return None
        self._sync_active()
        func.out(_t("status.unloading_model", model_id=key))
        try:
            model.llm.unload()
        except Exception as e:
            func.error(_t("error.unload_failed", model_id=key, e=e))
        self._idle.notify_all()
        self._publish_models()
        return key

    def unload_brain(self, model_id: Optional[str] = None) -> Optional[str]:
        """
        Frees one model (``model_id``) or every loaded model and the image model (None).
        It does not check whether they are in use: callers refuse a busy unload first.

        Returns:
            The key of what was unloaded (several keys joined by ", "), or None when nothing was.
        """
        with self._lock:
            if model_id is not None:
                key = self.model_key(model_id)
                if self.image_engine is not None and self.image_engine.key == key:
                    return self._unload_image()
                unloaded = self._unload_model(key)
                self._publish_activity()
                return unloaded
            image_key = self._unload_image()
            keys = [k for k in self._pool.keys() if self._unload_model(k)]
            self._drop_foreign()
            if keys:
                self._publish_activity()
            return ", ".join(keys) or image_key

    # --- image generation -----------------------------------------------------------------

    def _image_config(self, key: str):
        from ai.core.images.image_config import ImageConfigError, ImageModelConfig
        path = self.orchestrator.find_config_file(key)
        if path is None:
            available = ", ".join(c["key"] for c in self.list_image_models()) or "none"
            raise ModelNotFoundError(_t("error.image_model_not_found", key=key, available=available))
        try:
            return ImageModelConfig.from_dict(EngineManager.load_config(path), key)
        except ImageConfigError as e:
            raise ModelLoadError(str(e)) from e
        except Exception as e:
            raise ModelLoadError(_t("error.invalid_model_config", path=path, e=e)) from e

    def list_image_models(self) -> list:
        """The image model configs (``model_type`` sd_cpp), as list_model_configs lists them."""
        from ai.core.images.image_config import IMAGE_MODEL_TYPES
        return [c for c in self.list_model_configs() if str(c.get("model_type", "")).lower() in IMAGE_MODEL_TYPES]

    def _unload_image(self) -> Optional[str]:
        """Stops the image model's worker (freeing its GPU memory). Returns its key, or None."""
        with self._lock:
            engine, self.image_engine = self.image_engine, None
            if engine is None:
                return None
            func.out(_t("status.unloading_image_model", key=engine.key))
            try:
                engine.unload()
            except Exception as e:
                func.error(_t("error.image_model_unload_failed", key=engine.key, e=e))
            ProcessManager.set_state("model", "")
            return engine.key

    def generate_image(self, model_id: Optional[str], request: dict, on_busy: str = ON_BUSY_WAIT,
                       client: str = "", on_progress: Optional[Callable[[dict], None]] = None) -> dict:
        """
        Generates images with image model ``model_id`` (default DEFAULT_IMAGE_MODEL).

        The image model and the LLM never share the GPU: a loaded LLM is unloaded first (waiting,
        refusing or cancelling its work per ``on_busy``, as a model swap does), and the next chat
        request unloads the image model again. Loading and generating run outside the hub lock;
        while they run the hub is busy, so no swap can pull the model away.

        Args:
            request: prompt, negative_prompt, n, size or width/height, steps, cfg_scale, seed,
                     sample_method (see image_config.build_job).
            on_progress: called with the worker's ``loading`` / ``progress`` events.

        Returns:
            ``{model, images: [{png_b64, seed}], width, height, steps, load_s, generate_s}``.

        Raises:
            ModelNotFoundError, ModelLoadError, ModelBusyError, ImageConfigError (bad request),
            ImageEngineError (the worker failed).
        """
        from ai.core.images.image_config import DEFAULT_IMAGE_MODEL, build_job
        from ai.core.images.sd_cpp_engine import ImageEngineError, SdCppImageEngine

        if self.relay_url:
            raise ModelLoadError(_t("error.relay_image_requests_not_supported"))
        from ai.entities.model_enums import ModelType
        if not EngineManager.is_engine_installed(ModelType.SD_CPP):
            raise ModelLoadError(_t("error.image_engine_not_installed"))
        key = self.model_key(model_id or DEFAULT_IMAGE_MODEL)
        config = self._image_config(key)
        job = build_job(config, request)

        with self._lock:
            # A swap already queued, or a chat model loading, goes first.
            self._idle.wait_for(lambda: (not self._evicting or key in self._evicting.values()) and not self._loading,
                                timeout=self.SWAP_WAIT_TIMEOUT)
            self._drop_foreign(key)
            if len(self._pool):
                if self._pool.busy:
                    self._wait_for_models(list(self._pool), key, on_busy)
                if len(self._pool):
                    func.out(_t("status.image_model_swapping", current_model_id=", ".join(self._pool.keys()), key=key))
                    for loaded in self._pool.keys():
                        self._unload_model(loaded)
                    ProcessManager.set_state("model", "")
            if self.image_engine is not None and self.image_engine.key != key:
                if self._image_jobs:
                    self._wait_for_images(key, on_busy)
                self._unload_image()
            if self.image_engine is None:
                self.image_engine = SdCppImageEngine(key, config)
            engine = self.image_engine
            self._image_jobs += 1
            self._image_clients.append(client)
            self._publish_activity()

        try:
            fresh = engine.load_s is None
            if fresh:
                func.out(_t("status.loading_image_model", key=key))
            load_s = engine.load(on_progress)
            if fresh:
                ProcessManager.set_state("model", key)
                func.out(_t("status.image_model_is_hot", key=key, load_s=load_s))
            result = engine.generate(job, on_progress)
        except ImageEngineError:
            with self._lock:
                if self.image_engine is engine and not engine.alive:
                    self.image_engine = None  # a dead worker: the next request starts a new one
            raise
        finally:
            with self._lock:
                self._image_jobs = max(0, self._image_jobs - 1)
                if client in self._image_clients:
                    self._image_clients.remove(client)
                self._idle.notify_all()
                self._publish_activity()

        return {"model": key, "images": result.get("images") or [], "width": job["width"],
                "height": job["height"], "steps": job["steps"], "load_s": load_s if fresh else 0.0,
                "generate_s": result.get("generate_s"), "vae_tiling": bool(result.get("vae_tiling"))}

    # --- idle unload ----------------------------------------------------------------------

    def idle_unload_seconds(self) -> float:
        """
        Idle time after which the loaded model is unloaded (SERVER_IDLE_UNLOAD_MINUTES,
        default 10). 0 = never. Always 0 in relay mode: there is no local model to free.
        """
        if self.relay_url:
            return 0.0
        value = None
        try:
            value = self.config.get(ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES) if self.config is not None else None
        except Exception:
            value = None
        if isinstance(value, bool) or not isinstance(value, (int, float, str)) or value == "":
            value = self.IDLE_UNLOAD_DEFAULT_MINUTES
        try:
            minutes = float(value)
        except ValueError:
            func.error(_t("error.invalid_idle_setting", value1=value, IDLE_UNLOAD_DEFAULT_MINUTES=self.IDLE_UNLOAD_DEFAULT_MINUTES))
            minutes = self.IDLE_UNLOAD_DEFAULT_MINUTES
        return max(0.0, minutes * 60.0)

    def unload_if_idle(self, idle_seconds: Optional[float] = None) -> Optional[str]:
        """
        Unloads each model nothing has used for ``idle_seconds`` (default: the setting); the
        others stay. Never a model in use, nor anything while a swap or a load is pending or
        knowledge is being built; the next request loads it again.

        Returns:
            The keys of the unloaded models (joined by ", "), or None when nothing was unloaded.
        """
        limit = self.idle_unload_seconds() if idle_seconds is None else idle_seconds
        if limit <= 0:
            return None
        with self._lock:
            if self._evicting or self._loading or self.knowledge_building:
                return None
            now = self._clock()
            unloaded = []
            for model in self._pool:
                idle = model.idle_seconds(now)
                if not model.busy and idle >= limit and self._unload_model(model.key):
                    func.out(_t("status.model_unloaded_idle", idle=int(idle // 60), key=model.key))
                    unloaded.append(model.key)
            idle = now - self._last_activity
            if self.image_engine is not None and not self._image_jobs and idle >= limit:
                key = self._unload_image()
                if key:
                    func.out(_t("status.model_unloaded_idle", idle=int(idle // 60), key=key))
                    unloaded.append(key)
            if not unloaded:
                return None
            self._publish_activity()
            return ", ".join(unloaded)

    def _write_default_settings(self) -> None:
        """A config.json without the server's memory settings gets their defaults, so they are easy to find."""
        if self.relay_url or self.config is None or not hasattr(self.config, "add_missing_to_file"):
            return
        defaults = {ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES: self.IDLE_UNLOAD_DEFAULT_MINUTES,
                    ProgramSetting.SERVER_MAX_LOADED_MODELS: self.MAX_LOADED_MODELS_DEFAULT}
        try:
            missing = {name: value for name, value in defaults.items() if self.config.get(name) is None}
            if missing:
                self.config.add_missing_to_file(missing)
        except Exception as e:
            func.debug(f"BrainHub: cannot write the server settings to config.json: {e}")

    def start_idle_unloader(self) -> bool:
        """
        Starts the background thread that calls ``unload_if_idle`` every IDLE_CHECK_SECONDS.
        Does nothing when the setting is 0, in relay mode, or when it already runs.
        A config.json without the setting gets it written with the default, so it is easy to find.

        Returns:
            True when the thread runs.
        """
        self._write_default_settings()
        limit = self.idle_unload_seconds()
        if limit <= 0:
            return False
        if self._idle_thread and self._idle_thread.is_alive():
            return True
        self._idle_stop.clear()

        def loop():
            while not self._idle_stop.wait(self.IDLE_CHECK_SECONDS):
                try:
                    self.unload_if_idle(limit)
                except Exception as e:  # the unloader must never die on one bad check
                    func.error(_t("error.idle_unload_check_failed", e=e))

        self._idle_thread = threading.Thread(target=loop, name="brain-idle-unload", daemon=True)
        self._idle_thread.start()
        func.out(_t("status.idle_unloader_started", limit=limit / 60))
        return True

    def stop_idle_unloader(self) -> None:
        self._idle_stop.set()
        if self.fallback is not None:
            self.fallback.stop()

    @staticmethod
    def is_loadable(config_data: dict) -> bool:
        """
        Whether a config is a chat model the server can load: any engine except ``jarvis`` (a client
        of this server) and image models (they go through generate_image).
        """
        from ai.core.images.image_config import is_image_config
        return str(config_data.get("model_type", "")).lower() != "jarvis" and not is_image_config(config_data)

    @staticmethod
    def has_vision(config_data: dict) -> bool:
        """Whether a config's model can read images: Gemini, or GGUF with a vision projector."""
        model_type = str(config_data.get("model_type", "")).lower()
        properties = config_data.get("model_properties") or {}
        return model_type == "gemini" or (model_type == "gguf" and bool(properties.get("mmproj_filename")))

    def list_model_configs(self, folder: Optional[str] = None) -> list:
        """
        Every model config the server knows, subfolders included, loadable or not.

        Args:
            folder: Optional subfolder of the models folder ("chat"); only configs under it are
                    listed. Keys stay full paths ("chat/small"), so they can be sent as ``model``.

        Returns:
            Dicts sorted by key: ``key`` (what a request sends as ``model``), ``source`` and
            ``has_default`` (see services/model_configs.py), ``model_name``
            (display name), ``model_type``, ``vision`` (reads images) and ``loadable`` (False for ``jarvis`` client configs
            and for files that are not valid JSON, which also carry ``error``).
        """
        prefix = ""
        if folder:
            prefix = folder.strip().replace("\\", "/").strip("/").lower()
            prefix = f"{prefix}/" if prefix else ""
        if self.relay_url:
            return [dict(c) for c in self._remote_model_configs() if not prefix or c["key"].startswith(prefix)]
        from ai.modules.server.services import model_configs
        configs = []
        for key, path in self.orchestrator.list_config_files().items():
            if prefix and not key.lower().startswith(prefix):
                continue
            entry = {"key": key.lower(), "model_name": key, "model_type": "", "loadable": False, "vision": False,
                     "n_ctx": None, "max_new_tokens": None}
            # user: the user's own file (editable, deletable); has_default: deleting it brings a system one back
            entry["source"] = model_configs.source_of(path)
            try:
                entry["has_default"] = entry["source"] == "user" and model_configs.has_default(key)
            except model_configs.ModelConfigError:
                entry["has_default"] = False
            try:
                data = EngineManager.load_config(path)
                entry["model_name"] = data.get("model_name") or key
                entry["model_type"] = str(data.get("model_type", ""))
                entry["loadable"] = self.is_loadable(data)
                entry["vision"] = self.has_vision(data)
                properties = data.get("model_properties") or {}
                entry["n_ctx"] = properties.get("n_ctx")
                entry["max_new_tokens"] = properties.get("max_new_tokens")
            except Exception as e:
                entry["error"] = str(e)
            configs.append(entry)
        return configs

    # --- relay mode ----------------------------------------------------------------------

    def _relay_get(self, path: str, params: Optional[dict] = None):
        import httpx
        response = httpx.get(f"{self.relay_url}{path}", params=params, timeout=self.RELAY_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def relay_health(self) -> dict:
        """The Brain Server's ``/api/health``. Raises on a network or HTTP error."""
        return self._relay_get("/api/health")

    def _remote_model_configs(self, refresh: bool = False) -> list:
        """
        The Brain Server's model configs (cached RELAY_CACHE_SECONDS), keys unchanged so a client
        sends exactly what the Brain Server knows; ``vision`` is the Brain Server's (images are
        forwarded). An unreachable Brain Server gives an empty list.
        """
        import time
        cached = self._relay_cache
        if not refresh and cached and time.monotonic() - cached[0] < self.RELAY_CACHE_SECONDS:
            return cached[1]
        try:
            data = self._relay_get("/api/v1/model-configs")
            if not isinstance(data, list):
                raise ValueError(_t("error.remote_model_list_format_error", data=type(data).__name__))
        except Exception as e:
            func.error(_t("error.brain_server_model_list_failed", relay_url=self.relay_url, e=e))
            self._relay_list_failed = True
            return cached[1] if cached else self._fallback_model_configs()
        self._relay_list_failed = False
        configs = []
        for item in data:
            if not isinstance(item, dict) or not item.get("key"):
                continue
            entry = dict(item)
            entry["key"] = self.model_key(str(item["key"]))
            entry["vision"] = bool(item.get("vision"))
            entry.setdefault("loadable", False)
            configs.append(entry)
        self._relay_cache = (time.monotonic(), configs)
        return configs

    def _fallback_model_configs(self) -> list:
        """
        While the Brain Server cannot list its models: the local fallback model, when turned on, so
        a client still has a model to choose (its calls are answered locally until the server is back).
        """
        fallback = self.fallback
        if fallback is None or not fallback.enabled or not fallback.model:
            return []
        return [{"key": self.model_key(fallback.model), "model_name": fallback.model, "model_type": "jarvis",
                 "loadable": True, "vision": False, "fallback": True, "n_ctx": None, "max_new_tokens": None}]

    def _relay_config(self, key: str, on_busy: str) -> dict:
        """
        A ``jarvis`` config that sends inference for ``key`` to the Brain Server.

        Raises:
            ModelNotFoundError: The Brain Server has no loadable model ``key``.
        """
        entry = next((c for c in self._remote_model_configs() if c["key"] == key), None)
        if entry is None:  # maybe added on the Brain Server since the last listing
            entry = next((c for c in self._remote_model_configs(refresh=True) if c["key"] == key), None)
        if entry is None and self._relay_list_failed:
            # The Brain Server did not answer the listing (e.g. busy generating): send the request
            # anyway, it answers 404 with the reason if it has no such model.
            func.out(_t("warn.brain_server_model_list_unavailable", key=key), level="WARNING")
            entry = {"key": key, "loadable": True, "vision": True}  # the Brain Server refuses images it cannot read
        if entry is None or not entry.get("loadable"):
            raise ModelNotFoundError(
                _t("error.model_not_found_on_brain_server", key=key, relay_url=self.relay_url, value1=', '.join(self.list_available_models()) or 'none'))
        properties = {
            "base_url": self.relay_url,
            "server_model": key,
            "on_busy": on_busy,
            "session_folder": self.RELAY_SESSION_FOLDER,
            "vision": bool(entry.get("vision")),
        }
        for name in ("n_ctx", "max_new_tokens"):
            if entry.get(name):
                properties[name] = entry[name]
        return {"model_name": key, "model_type": "jarvis", "model_properties": properties}

    def list_available_models(self) -> list:
        """
        The model keys a request may ask for: loadable configs only, subfolders included.

        Returns:
            Sorted model keys ("small", "agents/lite").
        """
        return [c["key"] for c in self.list_model_configs() if c["loadable"]]

    def get_stats(self, model_id: Optional[str] = None) -> dict:
        """
        Extracts the 'fuel gauge' statistics from a loaded model.

        Args:
            model_id: The loaded model to read (default: the most recently used one).

        Returns:
            A dictionary containing usage metrics, or {"active": False} if that model is not loaded.
        """
        with self._lock:
            if model_id:
                model = self._pool.get(self.model_key(model_id))
                key, llm = (model.key, model.llm) if model is not None else (None, None)
            else:
                key, llm = self.current_model_id, self.orchestrator.llm
        if not llm:
            return {"active": False}

        stats = llm.token_info_count
        return {
            "active": True,
            "model": key,
            "prompt_tokens": stats.prompt_count,
            "total_tokens": stats.total_prompt_count,
            "output_tokens": stats.printed_tokens_count,
            "window": stats.max_context_window,
            "usage_percent": (
                round((stats.prompt_count / stats.max_context_window * 100), 2)
                if stats.max_context_window > 0
                else 0
            ),
        }
