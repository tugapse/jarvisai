"""
Relay fallback: a relay server answers with a model of its own machine while the Brain Server is down.

Off by default (RELAY_FALLBACK_ENABLED). A machine without a GPU (think) keeps it off: loading a
model there is slow. When on, every model call of the relay client first asks the Brain Server
(a short ``/api/health`` probe). Only a Brain Server that cannot be reached (connection refused,
no route, connect timeout, gateway error) sends the call to RELAY_FALLBACK_MODEL, a local config
loaded on first use and unloaded after SERVER_IDLE_UNLOAD_MINUTES without use. A Brain Server that
is slow or busy is not "down": its call waits as before. The next call asks the Brain Server
again, so the relay is used again as soon as it is back.

Turned on and off with ``ai server fallback`` or the web client's System page
(GET/PUT /api/v1/brain/fallback); both persist the settings in config.json.
"""

import contextlib
import contextvars
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import ai.functions as func
from ai.config import ProgramSetting
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.relay_fallback.{key}", **kwargs)


DOWN_STATUS = {502, 504}  # a gateway in front of the Brain Server answered: the server itself did not


# Who hears that a call was answered locally: set by the code serving a request (a web chat
# stream, an agent run), read where the fallback happens. A ContextVar follows asyncio.to_thread.
_notifier: contextvars.ContextVar = contextvars.ContextVar("relay_fallback_notifier", default=None)


@contextlib.contextmanager
def fallback_notices(callback: Callable[[Dict[str, Any]], None]):
    """Within the block, ``callback(notice)`` hears every call answered by a local fallback model."""
    token = _notifier.set(callback)
    try:
        yield
    finally:
        _notifier.reset(token)


def set_fallback_notifier(callback: Optional[Callable[[Dict[str, Any]], None]]) -> None:
    """Sets the notifier for the rest of this thread/context (an agent run's own thread)."""
    _notifier.set(callback)


def notify_fallback(notice: Dict[str, Any], log_unheard: bool = False) -> None:
    """
    Tells the current listener (if any) that a call was answered locally. ``log_unheard``: with
    no listener, print it (a CLI hearing that the server it asked answered with a local model).
    """
    callback = _notifier.get()
    if callback is None:
        if log_unheard:
            func.out(notice.get("text") or notice_text(notice), level="WARNING")
        return
    try:
        callback(dict(notice))
    except Exception as e:
        func.debug(f"RelayFallback: notice listener failed: {e}")


def notice_text(notice: Dict[str, Any]) -> str:
    """The line a user sees: which machine was down and what answered instead."""
    where = notice.get("host") or _t("label.this_machine")
    text = (_t("label.brain_server_unreachable", notice=notice.get('relay') or 'The Brain Server', notice1=notice.get('model'), where=where))
    if notice.get("trimmed"):
        text += (" " + _t("label.context_trimmed", notice=notice['trimmed']))
    return text


def estimate_tokens(messages: List[Dict[str, Any]]) -> int:
    return sum(len(m.get("content") or "") if isinstance(m.get("content"), str) else 1000 for m in messages) // 3


def fit_messages(messages: List[Dict[str, Any]], budget: int,
                 count: Callable[[List[Dict[str, Any]]], int] = estimate_tokens):
    """
    The messages cut down to ``budget`` tokens for a model with a smaller context: system messages
    and the last message stay, the oldest others go first; a last message still too long keeps
    its end. Returns (messages, how many were left out).
    """
    if budget <= 0 or count(messages) <= budget:
        return messages, 0
    system = [m for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    dropped = 0
    while len(rest) > 1 and count(system + rest) > budget:
        rest.pop(0)
        dropped += 1
    kept = system + rest
    over = count(kept) - budget
    if over > 0 and rest and isinstance(rest[-1].get("content"), str):
        content = rest[-1]["content"]
        tokens = max(1, count([rest[-1]]))
        keep = int(len(content) * max(0, tokens - over) / tokens)
        rest[-1] = dict(rest[-1], content=content[len(content) - keep:] if keep else "")
        kept = system + rest
    return kept, dropped


class FallbackError(ValueError):
    """A fallback setting cannot be applied (unknown or not loadable model)."""


def connect_failure(exc: BaseException) -> bool:
    """True when ``exc`` (or what caused it) means the server could not be reached at all."""
    import httpx
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            return True
        if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None \
                and exc.response.status_code in DOWN_STATUS:
            return True
        if getattr(exc, "status", None) in DOWN_STATUS:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "on", "yes", "enabled")


class RelayFallback:
    """The fallback settings, the local model it loads and what happened last."""

    PROBE_CONNECT_TIMEOUT = 2.0  # seconds to open a connection to the Brain Server
    PROBE_READ_TIMEOUT = 5.0     # a server that connects but answers slowly is busy, not down
    IDLE_CHECK_SECONDS = 30.0
    IDLE_UNLOAD_DEFAULT_MINUTES = 10

    def __init__(self, config, relay_url: str,
                 list_configs: Optional[Callable[[], List[dict]]] = None,
                 load_model: Optional[Callable[[str], Any]] = None,
                 probe: Optional[Callable[[], Optional[str]]] = None,
                 clock: Callable[[], float] = time.monotonic,
                 model: Optional[str] = None):
        """
        Args:
            config: The ProgramConfig (settings are read live, so a change applies to the next call).
            relay_url: The Brain Server URL.
            list_configs: The local model configs (``key``, ``loadable``...); default: this machine's.
            load_model: Loads a local config by key and returns the model; default: a ModelOrchestrator.
            probe: Returns why the Brain Server is down, or None when it is up; default: ``/api/health``.
            model: A fixed local model, always on (a CLI ``jarvis`` config's ``fallback_model``);
                   None reads RELAY_FALLBACK_ENABLED / RELAY_FALLBACK_MODEL (the relay server).
        """
        self._fixed_model = (model or "").strip() or None
        self.config = config
        self.relay_url = relay_url.rstrip("/")
        self._list_configs = list_configs or self._default_list_configs
        self._load_model = load_model or self._default_load_model
        self._probe = probe or self._default_probe
        self._clock = clock
        self._lock = threading.RLock()
        self.llm = None              # the loaded local model
        self.loaded_key: Optional[str] = None
        self._last_used = clock()
        self.last: Optional[Dict[str, Any]] = None  # the last call answered locally
        self.calls = 0                # calls answered locally since the server started
        self._idle_stop = threading.Event()
        self._idle_thread: Optional[threading.Thread] = None

    # --- settings ------------------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        if self._fixed_model:
            return True
        return parse_bool(self.config.get(ProgramSetting.RELAY_FALLBACK_ENABLED, False))

    @property
    def model(self) -> str:
        if self._fixed_model:
            return self._fixed_model
        return str(self.config.get(ProgramSetting.RELAY_FALLBACK_MODEL) or "").strip()

    def local_models(self) -> List[str]:
        """The local configs the fallback may load (any engine except ``jarvis``)."""
        try:
            return [c["key"] for c in self._list_configs() if c.get("loadable")]
        except Exception as e:
            func.error(_t("error.cannot_list_local_model_configs", e=e))
            return []

    def configure(self, enabled: Optional[bool] = None, model: Optional[str] = None) -> Dict[str, Any]:
        """
        Changes the settings, writes them to config.json and applies them to the next call. Turning
        the fallback off, or choosing another model, unloads the local model.

        Raises:
            FallbackError: ``model`` is not a loadable local config, or enabling without a model.
        """
        with self._lock:
            new_model = self.model if model is None else str(model).strip()
            if model is not None and new_model:
                available = self.local_models()
                match = next((k for k in available if k.lower() == new_model.lower().removesuffix(".json")), None)
                if match is None:
                    raise FallbackError(_t("error.invalid_model_config", new_model=new_model, available=', '.join(available) or 'none'))
                new_model = match
            new_enabled = self.enabled if enabled is None else bool(enabled)
            if new_enabled and not new_model:
                raise FallbackError(_t("error.must_select_model_first"))
            values = {ProgramSetting.RELAY_FALLBACK_ENABLED: new_enabled,
                      ProgramSetting.RELAY_FALLBACK_MODEL: new_model}
            for key, value in values.items():
                self.config.set(key, value)
            if hasattr(self.config, "update_file"):
                self.config.update_file(values)
            if not new_enabled or (self.loaded_key and self.loaded_key != new_model):
                self.unload()
            func.out(_t("status.fallback_enabled_state", new_enabled='on, local model ' + new_model if new_enabled else 'off'))
            return self.status()

    def status(self) -> Dict[str, Any]:
        return {
            "relay": self.relay_url,
            "enabled": self.enabled,
            "model": self.model or None,
            "models": self.local_models(),
            "loaded": self.loaded_key if self.llm is not None else None,
            "calls": self.calls,
            "last": dict(self.last) if self.last else None,
        }

    # --- per call ------------------------------------------------------------------------

    def relay_down(self) -> Optional[str]:
        """Why the Brain Server cannot be reached now, or None (up, or the fallback is off)."""
        if not self.enabled or not self.model:
            return None
        try:
            return self._probe()
        except Exception as e:  # a broken probe must never stop the relay call
            func.debug(f"RelayFallback: probe failed: {e}")
            return None

    def local_model(self):
        """The local fallback model, loaded on first use. Raises when it cannot load."""
        with self._lock:
            key = self.model
            if self.llm is not None and self.loaded_key == key:
                self._last_used = self._clock()
                return self.llm
            self.unload()
            func.out(_t("warn.loading_local_model", key=key), level="WARNING")
            self.llm = self._load_model(key)
            self.loaded_key = key
            self._last_used = self._clock()
            self._start_idle_unloader()
            return self.llm

    def record(self, reason: str) -> None:
        """Remembers a call answered locally (shown on the System page)."""
        self.calls += 1
        self._last_used = self._clock()
        self.last = {"at": datetime.now().isoformat(timespec="seconds"), "model": self.loaded_key or self.model,
                     "reason": reason}
        func.out(_t("warn.brain_server_unreachable_local_answer", relay_url=self.relay_url, reason=reason, last=self.last['model']), level="WARNING")

    def touch(self) -> None:
        self._last_used = self._clock()

    # --- unload --------------------------------------------------------------------------

    def unload(self) -> Optional[str]:
        with self._lock:
            llm, key = self.llm, self.loaded_key
            self.llm, self.loaded_key = None, None
            if llm is None:
                return None
            try:
                llm.unload()
            except Exception as e:
                func.error(_t("error.unload_failed", key=key, e=e))
            func.out(_t("status.local_model_unloaded", key=key))
            return key

    def idle_unload_seconds(self) -> float:
        value = self.config.get(ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES)
        try:
            minutes = float(value) if value not in (None, "") and not isinstance(value, bool) \
                else self.IDLE_UNLOAD_DEFAULT_MINUTES
        except (TypeError, ValueError):
            minutes = self.IDLE_UNLOAD_DEFAULT_MINUTES
        return max(0.0, minutes * 60.0)

    def unload_if_idle(self, idle_seconds: Optional[float] = None) -> Optional[str]:
        limit = self.idle_unload_seconds() if idle_seconds is None else idle_seconds
        if limit <= 0 or self.llm is None:
            return None
        slot = getattr(self.llm, "generation_slot", None)
        if slot is not None and getattr(slot, "running", 0):
            return None
        if self._clock() - self._last_used < limit:
            return None
        return self.unload()

    def _start_idle_unloader(self) -> None:
        if self._idle_thread and self._idle_thread.is_alive():
            return
        self._idle_stop.clear()

        def loop():
            while not self._idle_stop.wait(self.IDLE_CHECK_SECONDS):
                try:
                    self.unload_if_idle()
                except Exception as e:
                    func.error(_t("error.idle_unload_check_failed", e=e))

        self._idle_thread = threading.Thread(target=loop, name="relay-fallback-idle", daemon=True)
        self._idle_thread.start()

    def stop(self) -> None:
        self._idle_stop.set()
        self.unload()

    # --- defaults ------------------------------------------------------------------------

    def _default_probe(self) -> Optional[str]:
        import httpx
        try:
            response = httpx.get(f"{self.relay_url}/api/health",
                                 timeout=httpx.Timeout(self.PROBE_READ_TIMEOUT, connect=self.PROBE_CONNECT_TIMEOUT))
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            return f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        except httpx.HTTPError:
            return None  # connected, but slow or cut: busy, not down
        if response.status_code in DOWN_STATUS:
            return f"HTTP {response.status_code}"
        return None

    @staticmethod
    def _default_list_configs() -> List[dict]:
        from ai.services.engine_manager import EngineManager
        from ai.services.model_orchestrator import ModelOrchestrator
        configs = []
        for key, path in ModelOrchestrator.list_config_files().items():
            try:
                data = EngineManager.load_config(path)
            except Exception:
                continue
            configs.append({"key": key,
                            "loadable": str(data.get("model_type", "")).lower() not in ("", "jarvis")})
        return configs

    def _default_load_model(self, key: str):
        from ai.services.model_orchestrator import ModelOrchestrator
        orchestrator = ModelOrchestrator(self.config)
        llm = orchestrator.load(model_config_name=key, system_prompt="", raise_errors=True, gpu_fallback=True)
        llm.intercept_tools = False  # inference only, like the hub's own model
        return llm
