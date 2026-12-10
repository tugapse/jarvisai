import os
import threading
import time
import weakref
from typing import Callable, Dict, List, Optional
import ai.functions as func
from ai.config import ProgramConfig, ProgramSetting
from ai.services.history_manager import HistoryManager
from ai.services.model_orchestrator import ModelOrchestrator
from ai.services.engine_manager import EngineManager
from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
from ai.services.process_manager import ProcessManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.brain_hub.{key}", **kwargs)


ON_BUSY_WAIT = "wait"    # queue the swap until the current work finishes
ON_BUSY_FAIL = "fail"    # refuse the swap (ModelBusyError)
ON_BUSY_FORCE = "force"  # cancel the current work, then swap: only on an explicit user request
ON_BUSY_POLICIES = (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE)


class ModelLease:
    """One use of the loaded model (a chat generation). ``release`` is idempotent."""

    def __init__(self, hub: "BrainHub", client: str = ""):
        self._hub = hub
        self._released = False
        self.client = client  # who it generates for ("think: agent: thinking"), for the activity line

    @property
    def released(self) -> bool:
        return self._released

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._hub._end_generation(self)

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
    """
    RELAY_TIMEOUT = 5.0          # seconds for the Brain Server's model list / health
    RELAY_CACHE_SECONDS = 10.0   # the remote model list is reused this long
    RELAY_SESSION_FOLDER = "relay"  # where the Brain Server keeps the history of relayed calls
    IDLE_UNLOAD_DEFAULT_MINUTES = 10  # SERVER_IDLE_UNLOAD_MINUTES when unset
    IDLE_CHECK_SECONDS = 30.0         # how often the idle unloader looks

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
        self.current_model_id: Optional[str] = None
        # Serialises load/unload: a swap must not run while another request is swapping.
        self._lock = threading.RLock()
        # Signalled whenever the model stops being in use, so a waiting swap can proceed.
        self._idle = threading.Condition(self._lock)
        self._generations = 0           # chat generations holding a ModelLease
        self._leases: List[ModelLease] = []  # those leases, for who they generate
        self._agent_runs = 0            # web agent runs in progress; each uses the model for its whole run
        # Image generation: the image model takes the GPU instead of the LLM, never beside it.
        self.image_engine = None        # SdCppImageEngine while an image model is loaded
        self._image_jobs = 0            # image requests loading or generating
        self._image_clients: List[str] = []  # who they generate for, for the activity line
        self.knowledge_building = False  # a knowledge build (server API) uses the model
        self._swap_target: Optional[str] = None
        self._cancel_hooks: List[Callable[[], None]] = []
        self._clock = time.monotonic
        self._last_activity = self._clock()  # last load, generation start/end or agent start/end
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
    def agent_running(self) -> bool:
        """True while web agent runs use the model; chat requests are refused meanwhile."""
        return self._agent_runs > 0

    @agent_running.setter
    def agent_running(self, value: bool) -> None:
        """True: one more run started; False: one run ended (several runs may share the model)."""
        with self._lock:
            self._agent_runs = self._agent_runs + 1 if value else max(0, self._agent_runs - 1)
            self._idle.notify_all()
            self._publish_activity()

    @property
    def agent_runs(self) -> int:
        """How many web agent runs use the model now."""
        return self._agent_runs

    @property
    def busy(self) -> bool:
        """True while any chat generation, agent run or image request uses the loaded model."""
        return self._generations > 0 or self.agent_running or self._image_jobs > 0

    def add_cancel_hook(self, hook: Callable[[], None]) -> None:
        """Registers a callable that cancels long-running work (an agent run) for a forced swap."""
        self._cancel_hooks.append(hook)

    def acquire(self, model_id: str, system_prompt: str, model_config_data: Optional[dict] = None,
                on_busy: str = ON_BUSY_WAIT, client: str = "") -> ModelLease:
        """
        Loads ``model_id`` (see get_brain) and takes a lease on it in one step, so no swap can
        slip in between. Release the lease when the generation ends.

        ``client``: who the generation is for ("think: agent: thinking"), shown in the activity line.
        """
        with self._lock:
            self.get_brain(model_id, system_prompt, model_config_data, on_busy=on_busy)
            self._generations += 1
            lease = ModelLease(self, client)
            self._leases.append(lease)
            self._publish_activity()
            return lease

    def stop_generation_for(self, lease: ModelLease) -> bool:
        """
        Stops the generation held by ``lease`` (its client went away), so the model is free
        sooner. The engine's stop event is shared by everything using the model, so it is set
        only when this lease is the model's sole user; otherwise that generation runs to its end.

        Returns:
            True when the stop was signalled.
        """
        with self._lock:
            sole_user = not lease.released and self._generations == 1 and not self.agent_running
            stop_event = getattr(self.orchestrator.llm, "stop_generation_event", None)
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

    def _end_generation(self, lease: Optional[ModelLease] = None) -> None:
        with self._lock:
            if lease is not None and lease in self._leases:
                self._leases.remove(lease)
            self._generations = max(0, self._generations - 1)
            self._idle.notify_all()
            self._publish_activity()

    def _generation_slot(self):
        """The loaded engine's GenerationSlot, or None (an engine that doesn't run one at a time)."""
        llm = getattr(self.orchestrator, "llm", None)
        slot = getattr(llm, "generation_slot", None) if llm is not None else None
        return slot if slot is not None and hasattr(slot, "running") else None

    def slot_usage(self) -> Optional[Dict[str, int]]:
        """
        ``{generating, queued}`` for the chat generations when the engine runs one at a time, else
        None. Queued counts every open request that is not generating yet: waiting for the engine
        or still preparing its prompt.
        """
        slot = self._generation_slot()
        if slot is None:
            return None
        generating = min(int(slot.running), self._generations) if self._generations else int(slot.running)
        return {"generating": generating, "queued": max(0, self._generations - generating)}

    def _describe_usage(self) -> str:
        parts = []
        if self.agent_running:
            parts.append(_t("label.agent_run") if self._agent_runs == 1 else _t("label.multiple_agent_runs", _agent_runs=self._agent_runs))
        if self._generations:
            usage = self.slot_usage()
            if usage is None or self.agent_running:
                parts.append(f"{self._generations} chat{'s' if self._generations > 1 else ''}")
            else:
                text = f"{usage['generating']} generating"
                if usage["queued"]:
                    text += _t("label.queued_requests", usage=usage['queued'])
                parts.append(text)
        if self._image_jobs:
            parts.append(_t("label.single_image_request") if self._image_jobs == 1 else _t("label.multiple_image_requests", _image_jobs=self._image_jobs))
        text = " and ".join(parts) or "nothing"
        clients = list(dict.fromkeys([lease.client for lease in self._leases if lease.client]
                                     + [c for c in self._image_clients if c]))
        if clients:
            text += (" " + _t("label.activity_for_clients", clients='; '.join(clients)))
        return text

    def _publish_activity(self) -> None:
        """Mirrors the hub state into the process registry (an agent run publishes its own lines)."""
        # Every change of use (load, generation start/end, agent start/end) is activity.
        self._last_activity = self._clock()
        if self.agent_running:
            return
        if self.busy:
            text = _t("status.busy_state", value1=self._describe_usage())
        else:
            loaded = self.current_model_id or (self.image_engine.key if self.image_engine is not None else None)
            text = _t("status.idle_state", loaded=loaded) if loaded else _t("status.idle_no_model")
        if self._swap_target:
            text += _t("status.swap_pending", _swap_target=self._swap_target)
        ProcessManager.set_state("activity", text)

    def _wait_until_idle(self, key: str, on_busy: str) -> None:
        """
        Called with the lock held when ``key`` differs from the loaded model and it is in use.

        Raises:
            ModelBusyError: ``fail``, or the wait timed out.
        """
        current = self.current_model_id or "unknown"
        if on_busy not in ON_BUSY_POLICIES:
            raise ValueError(_t("error.unknown_on_busy_policy", on_busy=on_busy, ON_BUSY_POLICIES=', '.join(ON_BUSY_POLICIES)))
        if on_busy == ON_BUSY_FAIL:
            raise ModelBusyError(_t("error.model_busy_not_swapping", current=current, value1=self._describe_usage(), key=key))

        timeout = self.SWAP_WAIT_TIMEOUT
        if on_busy == ON_BUSY_FORCE:
            func.out(_t("warn.forced_swap_cancellation", current=current, key=key, value1=self._describe_usage()), level="WARNING")
            for hook in self._cancel_hooks:
                try:
                    hook()
                except Exception as e:
                    func.error(_t("error.cancel_hook_failed", e=e))
            stop_event = getattr(self.orchestrator.llm, "stop_generation_event", None)
            if stop_event is not None:
                stop_event.set()
            if self.image_engine is not None and self._image_jobs:
                self.image_engine.cancel()
            timeout = self.FORCE_STOP_TIMEOUT

        func.out(_t("status.waiting_for_swap", current=current, value1=self._describe_usage(), key=key))
        self._swap_target = key
        self._publish_activity()
        try:
            if not self._idle.wait_for(lambda: not self.busy, timeout=timeout):
                raise ModelBusyError(
                    _t("error.model_busy_timeout", current=current, value1=self._describe_usage(), timeout=int(timeout), key=key))
        finally:
            self._swap_target = None
            self._idle.notify_all()  # requests queued behind the swap re-check once we release the lock
            self._publish_activity()

    def get_brain(self, model_id: str, system_prompt: str, model_config_data: Optional[dict] = None,
                  on_busy: str = ON_BUSY_WAIT):
        """
        Ensures the requested model is loaded and active for interaction.

        The new config is resolved before anything is unloaded, so a bad model name leaves the
        current model running. A different model is unloaded (freeing GPU memory) before the new
        one loads. If that load fails the hub is left empty, never half-loaded.

        A swap never interrupts work in progress unless asked: while the loaded model is in use
        (a chat generation or an agent run), ``on_busy`` decides — ``wait`` (queue the swap until
        it is free), ``fail`` (refuse) or ``force`` (cancel the work, then swap).

        Args:
            model_id: The model config key (e.g. "small", "agents/lite").
            system_prompt: The system-level instruction prompt for the model.
            model_config_data: Optional full model config sent by the client; its ``model_name``
                                becomes the model identity.
            on_busy: ``wait`` (default), ``fail`` or ``force``; see above.

        Returns:
            The active LLM object instance from the ModelOrchestrator.

        Raises:
            ModelNotFoundError: No config file exists for ``model_id``.
            ModelLoadError: The config exists but the engine failed to load it.
            ModelBusyError: The model is in use and ``on_busy`` refused or timed out waiting.
        """
        if model_config_data and "model_name" in model_config_data:
            model_id = model_config_data["model_name"]
        key = self.model_key(model_id)

        with self._lock:
            # A queued swap goes first: new work for the old model must not keep it busy forever.
            if self._swap_target and self._swap_target != key:
                self._idle.wait_for(lambda: self._swap_target is None, timeout=self.SWAP_WAIT_TIMEOUT)
            llm = self.orchestrator.llm
            if llm is not None and self.current_model_id == key:
                if getattr(llm, "system_prompt", None) != system_prompt:
                    func.debug(f"BrainHub: Updating system prompt for loaded model '{key}'.")
                    llm.system_prompt = system_prompt
                if self.relay_url:
                    llm.on_busy = on_busy  # the Brain Server applies this request's policy
                return llm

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
                raise ModelLoadError(
                    _t("error.jarvis_client_config", key=key))

            if llm is not None:
                if self.busy:
                    self._wait_until_idle(key, on_busy)
                    llm = self.orchestrator.llm
                    if llm is not None and self.current_model_id == key:
                        return llm  # another waiter already loaded it
                if llm is not None:
                    func.out(_t("status.model_swapping", current_model_id=self.current_model_id or 'unknown', key=key))
                    self.unload_brain()
            elif self.image_engine is not None:
                if self._image_jobs:
                    self._wait_until_idle(key, on_busy)
                    llm = self.orchestrator.llm
                    if llm is not None and self.current_model_id == key:
                        return llm  # another waiter already loaded it
                self._unload_image()

            try:
                self.orchestrator.load(
                    model_config_name=key,
                    system_prompt=system_prompt,
                    model_config_data=config_data,
                    raise_errors=True,
                    gpu_fallback=True,  # a full GPU must not leave the server without a model
                )
            except Exception as e:
                self.orchestrator.llm = None
                self.current_model_id = None
                raise ModelLoadError(_t("error.model_load_failed", key=key, e=e)) from e

            self.current_model_id = key
            # Inference only: the chat's tool interception would cut answers at '____' / '<|'.
            if self.orchestrator.llm is not None:
                self.orchestrator.llm.intercept_tools = False
                if self.fallback is not None:
                    self.orchestrator.llm.fallback = self.fallback
                slot = self._generation_slot()
                if slot is not None:
                    slot.subscribe(self._publish_activity)  # generating / queued in ai ps
            # The config key, not the display name: what a client sends to use this model.
            ProcessManager.set_state("model", key)
            self._idle.notify_all()
            self._publish_activity()
            func.out(_t("status.model_is_hot", key=key))
            return self.orchestrator.llm

    def unload_brain(self):
        """
        Frees the active model. The hub state is cleared even if the engine's unload fails,
        so the next request always starts from a known empty state.

        Returns:
            The key of the model that was unloaded, or None when none was loaded.
        """
        with self._lock:
            image_key = self._unload_image()
            llm = self.orchestrator.llm
            model_id = self.current_model_id
            self.orchestrator.llm = None
            self.orchestrator.active_model_name = ""
            self.current_model_id = None
            if llm is None:
                return image_key
            func.out(_t("status.unloading_model", model_id=model_id or 'unknown'))
            try:
                llm.unload()
            except Exception as e:
                func.error(_t("error.unload_failed", model_id=model_id or 'unknown', e=e))
            return model_id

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
            if self._swap_target and self._swap_target != key:
                self._idle.wait_for(lambda: self._swap_target is None, timeout=self.SWAP_WAIT_TIMEOUT)
            if self.orchestrator.llm is not None:
                if self.busy:
                    self._wait_until_idle(key, on_busy)
                if self.orchestrator.llm is not None:
                    func.out(_t("status.image_model_swapping", current_model_id=self.current_model_id or 'unknown', key=key))
                    self.unload_brain()
                    ProcessManager.set_state("model", "")
            if self.image_engine is not None and self.image_engine.key != key:
                if self._image_jobs:
                    self._wait_until_idle(key, on_busy)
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
        Unloads the model when nothing has used it for ``idle_seconds`` (default: the setting).
        Never while it is in use, swapping or building knowledge; the next request loads it again.

        Returns:
            The key of the unloaded model, or None when nothing was unloaded.
        """
        limit = self.idle_unload_seconds() if idle_seconds is None else idle_seconds
        if limit <= 0:
            return None
        with self._lock:
            if ((self.orchestrator.llm is None and self.image_engine is None) or self.busy or self._swap_target
                    or self.knowledge_building):
                return None
            idle = self._clock() - self._last_activity
            if idle < limit:
                return None
            key = self.unload_brain()
            if key:
                func.out(_t("status.model_unloaded_idle", idle=int(idle // 60), key=key))
                ProcessManager.set_state("model", "")
            self._publish_activity()
            return key

    def _write_idle_setting(self) -> None:
        if self.relay_url or self.config is None or not hasattr(self.config, "add_missing_to_file"):
            return
        try:
            if self.config.get(ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES) is None:
                self.config.add_missing_to_file(
                    {ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES: self.IDLE_UNLOAD_DEFAULT_MINUTES})
        except Exception as e:
            func.debug(f"BrainHub: cannot write SERVER_IDLE_UNLOAD_MINUTES to config.json: {e}")

    def start_idle_unloader(self) -> bool:
        """
        Starts the background thread that calls ``unload_if_idle`` every IDLE_CHECK_SECONDS.
        Does nothing when the setting is 0, in relay mode, or when it already runs.
        A config.json without the setting gets it written with the default, so it is easy to find.

        Returns:
            True when the thread runs.
        """
        self._write_idle_setting()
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

    def get_stats(self) -> dict:
        """
        Extracts the 'fuel gauge' statistics from the active model.

        Returns:
            A dictionary containing usage metrics, or {"active": False} if no model is loaded.
        """
        if not self.orchestrator.llm:
            return {"active": False}

        stats = self.orchestrator.llm.token_info_count
        return {
            "active": True,
            "model": self.current_model_id,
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