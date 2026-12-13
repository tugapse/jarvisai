import threading
import time
import weakref
from typing import Any, Callable, Dict, List, Optional, Tuple
import ai.functions as func
from ai.config import ProgramConfig, ProgramSetting
from ai.core.llms.load_errors import GpuMemoryError
from ai.services.model_orchestrator import ModelOrchestrator
from ai.services.engine_manager import EngineManager
from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
from ai.modules.server.hub_configs import HubConfigsMixin
from ai.modules.server.hub_history import HubHistoryMixin
from ai.modules.server.hub_idle import HubIdleMixin
from ai.modules.server.hub_images import HubImagesMixin
from ai.modules.server.model_pool import (LEASE_AGENT, LEASE_CHAT, ON_BUSY_FAIL, ON_BUSY_FORCE,  # noqa: F401 (re-exported)
                                          ON_BUSY_POLICIES, ON_BUSY_WAIT, LoadedModel, ModelPool,
                                          parse_max_models, release_memory)
from ai.services.process_manager import ProcessManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.brain_hub.{key}", **kwargs)


class ModelLease:
    """
    Represents a single usage instance of a loaded model (a chat generation or an agent run).
    This lease ensures the model remains loaded for the duration of the activity.
    The release method is idempotent.
    """

    def __init__(self, hub: "BrainHub", client: str = "", model_id: Optional[str] = None, llm: Any = None,
                 kind: str = LEASE_CHAT):
        """
        Initializes the ModelLease.

        Args:
            hub: The BrainHub instance managing the model pool.
            client: Identifier for the client/activity (e.g., "think: agent: thinking").
            model_id: The configuration key of the model being held.
            llm: The specific LLM engine instance associated with this lease.
            kind: The type of lease (LEASE_CHAT or LEASE_AGENT).
        """
        self._hub = hub
        self._released = False
        self.client = client      # who it works for ("think: agent: thinking"), for the activity line
        self.model_id = model_id  # the config key of the model it holds
        self.llm = llm            # that model's engine: generate with this, not orchestrator.llm
        self.kind = kind

    @property
    def released(self) -> bool:
        """
        Checks if the lease has been released.

        Returns:
            True if the lease has been released, False otherwise.
        """
        return self._released

    def release(self) -> None:
        """
        Releases the lease, allowing the model to potentially be unloaded or swapped.
        This method is idempotent.
        """
        if not self._released:
            self._released = True
            self._hub._end_lease(self)

    def __enter__(self):
        """
        Enters the context manager, returning the lease object.
        """
        return self

    def __exit__(self, *exc):
        """
        Exits the context manager, automatically releasing the lease.

        Args:
            *exc: Exception information from the context block.
        """
        self.release()


class BrainHub(HubHistoryMixin, HubConfigsMixin, HubIdleMixin, HubImagesMixin):
    """
    The Brain Server's models: manages the loading, unloading, and usage tracking of available models.

    This class orchestrates model lifecycle management. Mixins handle specific concerns:
    hub_history for chat session logging, hub_configs for configuration relay,
    hub_idle for automatic unloading of unused models, and hub_images for image generation.

    Multiple chat models can remain loaded concurrently (up to SERVER_MAX_LOADED_MODELS).
    Each request acquires a lease on the model it uses. Models with no leases are candidates
    for unloading when a new model needs a slot or GPU memory. The orchestrator's LLM and
    current_model_id track the most recently used model for single-caller convenience.
    """
    MAX_LOADED_MODELS_DEFAULT = 2     # SERVER_MAX_LOADED_MODELS when unset

    def __init__(self, config: ProgramConfig, relay_url: Optional[str] = None):
        """
        Initializes the BrainHub with the provided program configuration.

        Args:
            config: The global configuration object for the program.
            relay_url: If provided, the hub operates in relay mode, listing remote models
                        instead of using local configurations.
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
        

    @staticmethod
    def model_key(name: Optional[str]) -> str:
        """
        Generates a canonical, standardized key for a model based on its name.

        The key is derived from the model name, lowercased, path separators are normalized,
        and any trailing '.json' is removed.

        Args:
            name: The model name (can be None).

        Returns:
            The standardized model key string.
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
        """
        Gets the key of the most recently used loaded model.

        Returns:
            The model key string, or None if no models are loaded.
        """
        model = self._pool.mru
        return model.key if model is not None else None

    def loaded_models(self) -> List[str]:
        """
        Returns a list of keys for all currently loaded chat models, ordered by most recently used first.

        Returns:
            A list of model key strings.
        """
        with self._lock:
            return self._pool.keys()

    def loaded_models_info(self) -> List[Dict[str, Any]]:
        """
        Returns detailed usage information for every loaded chat model, ordered by most recently used first.

        Each dictionary contains metrics like busy status, generation count, agent runs, slot usage,
        and idle time.

        Returns:
            A list of dictionaries, each describing a loaded model.
        """
        with self._lock:
            now = self._clock()
            return [{"key": m.key, "busy": m.busy, "generations": m.generations, "agent_runs": m.agent_runs,
                     "slot": m.slot_usage(), "idle_seconds": int(m.idle_seconds(now)) if not m.busy else 0,
                     "clients": m.clients}
                    for m in reversed(list(self._pool))]

    @property
    def agent_running(self) -> bool:
        """
        Checks if any web agent run or knowledge build is currently utilizing a loaded model.

        Returns:
            True if an agent or knowledge build is active, False otherwise.
        """
        return self.agent_runs > 0

    @agent_running.setter
    def agent_running(self, value: bool) -> None:
        """
        Updates the agent running status.

        If True, increments the agent run count on the MRU model or increments orphan count if no model is loaded.
        If False, decrements the agent run count on an existing model or decrements the orphan count.
        Notifies waiting threads and publishes the activity state.

        Args:
            value: The new state (True or False).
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
        """
        Calculates the total number of active web agent runs across all loaded models and orphan runs.

        Returns:
            The total count of active agent runs.
        """
        return sum(m.agent_runs for m in self._pool) + self._orphan_agent_runs

    @property
    def busy(self) -> bool:
        """
        Checks if any activity (chat generation, agent run, or image request) is currently using a model.

        Returns:
            True if any resource is busy, False otherwise.
        """
        return self._pool.busy or self._orphan_agent_runs > 0 or self._image_jobs > 0

    def agent_running_on(self, model_id: str) -> bool:
        """
        Checks if a specific model is currently being used by an agent run or knowledge build.

        Args:
            model_id: The key of the model to check.

        Returns:
            True if the model is actively used by an agent, False otherwise.
        """
        with self._lock:
            if self._orphan_agent_runs:
                return True
            model = self._pool.get(self.model_key(model_id))
            return model is not None and model.agent_runs > 0

    def model_busy(self, model_id: str) -> bool:
        """
        Checks if a specific model is currently busy with any task (generation, agent run, etc.).

        Args:
            model_id: The key of the model to check.

        Returns:
            True if the model is busy, False otherwise.
        """
        with self._lock:
            model = self._pool.get(self.model_key(model_id))
            return model is not None and model.busy

    def add_cancel_hook(self, hook: Callable[[List[str]], None]) -> None:
        """
        Registers a callable hook to be executed when a model is forcibly swapped out.

        This hook receives the keys of the models being freed and should handle
        cancellation logic for long-running tasks.

        Args:
            hook: A callable that accepts a list of model keys.
        """
        self._cancel_hooks.append(hook)

    def acquire(self, model_id: str, system_prompt: str, model_config_data: Optional[dict] = None,
                on_busy: str = ON_BUSY_WAIT, client: str = "") -> ModelLease:
        """
        Loads the specified model if necessary and immediately acquires a chat lease on it.

        This operation is atomic: the model is guaranteed to be loaded before the lease is granted.

        Args:
            model_id: The configuration key of the model to use.
            system_prompt: The system-level instruction prompt for the model.
            model_config_data: Optional full model configuration data received from the client.
            on_busy: The policy to follow if the model is busy (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE).
            client: Identifier for the client making the request.

        Returns:
            A ModelLease object that must be released when the generation is complete.

        Raises:
            ModelNotFoundError: If the model configuration cannot be found.
            ModelLoadError: If the model fails to load its engine.
            ModelBusyError: If the model is busy and the `on_busy` policy dictates failure or timeout.
        """
        return self._lease(model_id, system_prompt, model_config_data, on_busy, client, LEASE_CHAT)

    def acquire_agent(self, model_id: Optional[str], on_busy: str = ON_BUSY_WAIT, client: str = "",
                      system_prompt: str = "") -> ModelLease:
        """
        Loads the specified model if necessary and immediately acquires an agent lease on it.

        This lease holds the model for the entire duration of the agent run or knowledge build.

        Args:
            model_id: The configuration key of the model to use (optional, can be None for MRU).
            on_busy: The policy to follow if the model is busy.
            client: Identifier for the client making the request.
            system_prompt: The system-level instruction prompt for the model.

        Returns:
            A ModelLease object that must be released when the agent run is complete.

        Raises:
            ModelNotFoundError: If the model configuration cannot be found.
            ModelLoadError: If the model fails to load its engine.
            ModelBusyError: If the model is busy and the `on_busy` policy dictates failure or timeout.
        """
        return self._lease(model_id, system_prompt, None, on_busy, client, LEASE_AGENT)

    def _lease(self, model_id, system_prompt, model_config_data, on_busy, client, kind) -> ModelLease:
        """
        Internal method to handle the atomic loading and leasing of a model.

        Args:
            model_id: The model ID.
            system_prompt: The system prompt.
            model_config_data: Optional config data.
            on_busy: The busy policy.
            client: The client identifier.
            kind: The lease type (LEASE_CHAT or LEASE_AGENT).

        Returns:
            The created ModelLease object.
        """
        def take(model: LoadedModel) -> ModelLease:
            lease = ModelLease(self, client, model.key, model.llm, kind)
            model.leases.append(lease)
            return lease

        _, lease = self._ensure_loaded(model_id, system_prompt, model_config_data, on_busy, take)
        return lease

    def stop_generation_for(self, lease: ModelLease) -> bool:
        """
        Signals the generation associated with a lease to stop early if it is the sole user.

        If the model is shared, the generation continues to completion.

        Args:
            lease: The ModelLease whose generation should be stopped.

        Returns:
            True if the stop signal was successfully sent, False otherwise.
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
        """
        Creates a finalizer that automatically releases the lease when the owner object is garbage collected.

        Args:
            owner: The object whose lifecycle should trigger the release.
            lease: The ModelLease to be released.
        """
        weakref.finalize(owner, lease.release)

    def _end_lease(self, lease: ModelLease) -> None:
        """
        Internal method to decrement usage counts and notify waiters when a lease is released.

        Args:
            lease: The ModelLease that has been released.
        """
        with self._lock:
            model = self._pool.get(lease.model_id)
            if model is not None and lease in model.leases:
                model.leases.remove(lease)
                model.last_activity = self._clock()
            self._idle.notify_all()
            self._publish_activity()

    def slot_usage(self, model_id: Optional[str] = None) -> Optional[Dict[str, int]]:
        """
        Calculates the current slot usage (generating vs. queued requests) for specified models.

        Args:
            model_id: Optional. If provided, usage is reported for only this model. If None, usage is aggregated across all loaded models.

        Returns:
            A dictionary containing 'generating' and 'queued' counts, or None if no models are loaded.
        """
        with self._lock:
            models = [self._pool.get(self.model_key(model_id))] if model_id else list(self._pool)
            usages = [usage for usage in (m.slot_usage() for m in models if m is not None) if usage is not None]
        if not usages:
            return None
        return {"generating": sum(u["generating"] for u in usages), "queued": sum(u["queued"] for u in usages)}

    def describe_usage(self, model_id: Optional[str] = None) -> str:
        """
        Provides a human-readable summary of what is currently using the specified model(s).

        Args:
            model_id: Optional. If provided, describes usage for that model. If None, describes usage for all loaded models and image jobs.

        Returns:
            A descriptive string summarizing current usage.
        """
        with self._lock:
            if not model_id:
                return self._describe_usage()
            model = self._pool.get(self.model_key(model_id))
            return self._describe_usage([model] if model is not None else [])

    def _describe_usage(self, models: Optional[List[LoadedModel]] = None) -> str:
        """
        Internal helper to generate the usage description string.

        Args:
            models: Optional list of models to describe. If None, all loaded models are used.

        Returns:
            The formatted usage description string.
        """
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
        """
        Updates the process registry state to reflect the current hub activity (busy/idle status).

        This method updates the 'activity' state in ProcessManager based on current usage.
        """
        # Every change of use (load, generation start/end, agent start/end) is activity.
        self._last_activity = self._clock()
        self._publish_models()
        if self.agent_running:
            return
        if self.busy:
            # "idle" / "busy:" open the line in every language: activity_state() reads them.
            text = f"busy: {self._describe_usage()}"
        else:
            loaded = ", ".join(self._pool.keys()) or (self.image_engine.key if self.image_engine is not None else None)
            text = f"idle ({loaded})" if loaded else "idle (no model)"
        if self._evicting:
            text += _t("status.swap_pending", _swap_target=", ".join(dict.fromkeys(self._evicting.values())))
        ProcessManager.set_state("activity", text)

    def _publish_models(self) -> None:
        """
        Updates the process registry state to list the currently loaded chat models.

        This updates the 'model' state in ProcessManager, reflecting the MRU order.
        """
        if self.image_engine is not None and not len(self._pool):
            return  # generate_image publishes the image model once it is loaded
        label = ", ".join(self._pool.keys())
        if label != self._published_models:
            self._published_models = label
            ProcessManager.set_state("model", label)

    def _wait_until_free(self, holders: List[str], key: str, on_busy: str, in_use: Callable[[], bool],
                         cancel: Callable[[], None], usage: Callable[[], str]) -> None:
        """
        Blocks execution until the specified models are no longer in use, based on the configured busy policy.

        This method manages the waiting state, updating activity status and handling timeouts or cancellations.

        Args:
            holders: List of model keys that must be freed.
            key: The key of the model/request waiting for resources.
            on_busy: The policy (WAIT, FAIL, FORCE) to use if models are busy.
            in_use: A callable that returns True if any of the holders are currently in use.
            cancel: A callable to execute if ON_BUSY_FORCE is selected.
            usage: A callable to describe the current usage state for logging.

        Raises:
            ModelBusyError: If the policy is ON_BUSY_FAIL, or if the wait times out.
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
        """
        Wrapper around _wait_until_free specifically for loaded chat models.

        Args:
            models: List of LoadedModel instances that must be free.
            key: The key of the requesting model/process.
            on_busy: The busy policy.
        """
        self._wait_until_free([m.key for m in models], key, on_busy,
                              in_use=lambda: any(m.busy for m in models),
                              cancel=lambda: self._cancel_models(models),
                              usage=lambda: self._describe_usage(models))

    def _cancel_models(self, models: List[LoadedModel]) -> None:
        """
        Executes all registered cancellation hooks and signals stop events for the given models.

        Args:
            models: List of LoadedModel instances whose work needs to be cancelled.
        """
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

    # --- loading --------------------------------------------------------------------------

    def max_loaded_models(self) -> int:
        """
        Determines the maximum number of chat models allowed to be loaded simultaneously.

        If running in relay mode, this is always 0. Otherwise, it reads the
        SERVER_MAX_LOADED_MODELS setting from the configuration, defaulting to 2.

        Returns:
            The maximum allowed number of loaded models.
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

        This is the primary entry point for model acquisition. It handles the entire lifecycle:
        checking if the model is loaded, loading it if necessary (potentially evicting others),
        and finally returning the engine.

        Args:
            model_id: The model config key (e.g., "small", "agents/lite").
            system_prompt: The system-level instruction prompt for the model.
            model_config_data: Optional full model config sent by the client; its ``model_name``
                                becomes the model identity.
            on_busy: The policy to follow if the model is busy (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE).

        Returns:
            The model's engine (BaseModel).

        Raises:
            ModelNotFoundError: If no config file exists for ``model_id``.
            ModelLoadError: If the config exists but the engine failed to load it.
            ModelBusyError: If a model had to be freed, it is in use and ``on_busy`` refused or timed out.
        """
        model, _ = self._ensure_loaded(model_id, system_prompt, model_config_data, on_busy)
        return model.llm

    def _ensure_loaded(self, model_id, system_prompt: str, model_config_data: Optional[dict], on_busy: str,
                       on_ready: Optional[Callable[[LoadedModel], Any]] = None) -> Tuple[LoadedModel, Any]:
        """
        Atomically ensures that the requested model is loaded and registers a lease on it.

        This method loops until the model is successfully loaded and ready, handling contention
        by waiting or attempting to make room for the new model.

        Args:
            model_id: The model ID to ensure is loaded.
            system_prompt: The system prompt.
            model_config_data: Optional config data.
            on_busy: The busy policy.
            on_ready: An optional callback executed after the model is successfully loaded and ready.

        Returns:
            A tuple containing the LoadedModel instance and the result of the on_ready callback.

        Raises:
            ModelNotFoundError: If the configuration cannot be resolved.
            ModelLoadError: If loading fails for reasons other than resource contention.
            ModelBusyError: If resource contention prevents loading under the specified policy.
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
        """
        Marks the model as recently used and executes the optional on_ready callback while holding the lock.

        Args:
            model: The successfully loaded and added LoadedModel instance.
            on_ready: The callback function to execute.

        Returns:
            A tuple containing the model and the result of the callback.
        """
        self._pool.touch(model.key, self._clock())
        result = on_ready(model) if on_ready is not None else None
        self._sync_active()
        self._idle.notify_all()
        self._publish_activity()
        return model, result

    def _refresh(self, model: LoadedModel, system_prompt: str, on_busy: str) -> None:
        """
        Updates the loaded model's state based on the current request context (e.g., system prompt or busy policy).

        Args:
            model: The model instance to refresh.
            system_prompt: The system prompt from the current request.
            on_busy: The busy policy from the current request.
        """
        llm = model.llm
        if getattr(llm, "system_prompt", None) != system_prompt:
            func.debug(f"BrainHub: Updating system prompt for loaded model '{model.key}'.")
            llm.system_prompt = system_prompt
        if self.relay_url:
            llm.on_busy = on_busy  # the Brain Server applies this request's policy

    def _resolve_config(self, key: str, model_id, model_config_data: Optional[dict], on_busy: str) -> dict:
        """
        Determines and loads the configuration data for the requested model.

        It checks relay mode first, then attempts to find the config locally via the orchestrator.

        Args:
            key: The canonical model key.
            model_id: The original model ID string.
            model_config_data: Optional config data provided by the client.
            on_busy: The busy policy.

        Returns:
            The resolved configuration dictionary.

        Raises:
            ModelNotFoundError: If no configuration file can be found for the model ID.
            ModelLoadError: If the configuration file is invalid or if the model is a client configuration.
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
        Attempts to free up resources (GPU memory, pool slots) to accommodate the new model.

        This is called while holding the lock. It first drops foreign models, then handles
        image engine eviction, and finally attempts to swap out the least recently used model
        if the load limit is exceeded.

        Args:
            key: The key of the model needing space.
            on_busy: The busy policy.

        Returns:
            True if the system had to wait (meaning the lock was released and the caller must retry), False otherwise.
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
        """
        Unloads any LLM engine that was adopted by the orchestrator but is not currently tracked in the model pool.

        Args:
            key: Optional. If provided, logs the swap action against this key.
        """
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
        Loads the model engine for the given key. This runs under a separate load lock to serialize GPU memory access.

        If GPU memory is insufficient, it attempts to free resources by calling _free_gpu_for.
        If freeing resources is insufficient, it falls back to loading partially onto the GPU.

        Args:
            key: The model key.
            system_prompt: The system prompt.
            config: The model configuration.
            on_busy: The busy policy.

        Returns:
            The loaded LLM engine instance.

        Raises:
            GpuMemoryError: If memory cannot be freed or the partial load fails.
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
        Attempts to unload a model to free up GPU memory for the requested key.

        It prioritizes unloading idle models, falling back to busy models if allowed by the on_busy policy.

        Args:
            key: The key of the model attempting to load.
            on_busy: The busy policy.

        Returns:
            True if a model was successfully unloaded or if the wait succeeded, False otherwise.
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
        """
        Adds a newly loaded LLM engine to the model pool.

        Args:
            key: The model key.
            llm: The loaded LLM engine instance.

        Returns:
            The newly created LoadedModel instance.
        """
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
        """
        Ensures the orchestrator's active LLM pointer matches the most recently used model in the pool.

        This keeps single-caller interfaces consistent with the current state of the hub.
        """
        mru = self._pool.mru
        if mru is None:
            if self.orchestrator.llm is not None:
                self.orchestrator.adopt("", None)
        elif self.orchestrator.llm is not mru.llm:
            self.orchestrator.adopt(mru.key, mru.llm)

    def _unload_model(self, key: str) -> Optional[str]:
        """
        Removes a model from the pool and unloads its engine.

        Args:
            key: The key of the model to unload.

        Returns:
            The key of the unloaded model, or None if it was not found in the pool.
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
        Frees one specific model or all loaded models and the image model.

        If model_id is provided, only that model is unloaded (if not busy). If None, all
        chat models are unloaded, and the image engine is also unloaded.

        Args:
            model_id: Optional. The key of the model to unload. If None, all models are unloaded.

        Returns:
            A string containing the keys of all unloaded models, or None if nothing was unloaded.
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

    def get_stats(self, model_id: Optional[str] = None) -> dict:
        """
        Retrieves detailed performance and resource usage statistics for a specified model.

        Args:
            model_id: Optional. The key of the model to query. Defaults to the most recently used model.

        Returns:
            A dictionary containing usage metrics (tokens, window size, usage percentage),
            or {"active": False} if the model is not loaded.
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