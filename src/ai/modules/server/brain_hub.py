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
    return LocaleService.get_instance().get(f"modules.server.brain_hub.{key}", **kwargs)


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


class BrainHub(HubHistoryMixin, HubConfigsMixin, HubIdleMixin, HubImagesMixin):
    """
    The Brain Server's models: what is loaded, who uses it, loading and unloading.

    The other duties live in mixins: the chat session file (hub_history), the model configs and
    relay mode (hub_configs), idle unload (hub_idle) and image generation (hub_images).

    Several chat models can stay loaded at once (SERVER_MAX_LOADED_MODELS, default 2). Each
    request holds a lease on the model it asked for; a model nothing holds is the first to be
    unloaded when a new one needs its place or its GPU memory. ``orchestrator.llm`` and
    ``current_model_id`` follow the most recently used model, for callers that know only one.
    """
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
            # "idle" / "busy:" open the line in every language: activity_state() reads them.
            text = f"busy: {self._describe_usage()}"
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
