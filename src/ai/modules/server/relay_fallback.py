"""Relay fallback: a relay server answers with a model of its own machine while the Brain Server is down.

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
    """Translates a locale key, optionally providing keyword arguments for formatting."""
    return LocaleService.get_instance().get(f"modules.server.relay_fallback.{key}", **kwargs)


DOWN_STATUS = {502, 504}  # a gateway in front of the Brain Server answered: the server itself did not


# Who hears that a call was answered locally: set by the code serving a request (a web chat
# stream, an agent run), read where the fallback happens. A ContextVar follows asyncio.to_thread.
_notifier: contextvars.ContextVar = contextvars.ContextVar("relay_fallback_notifier", default=None)


@contextlib.contextmanager
def fallback_notices(callback: Callable[[Dict[str, Any]], None]):
    """
    Context manager that sets a callback to receive notifications whenever a call is answered
    by a local fallback model within the scope of the block.

    Args:
        callback: The function to call when a fallback occurs, receiving a notice dictionary.
    """
    token = _notifier.set(callback)
    try:
        yield
    finally:
        _notifier.reset(token)


def set_fallback_notifier(callback: Optional[Callable[[Dict[str, Any]], None]]) -> None:
    """
    Sets the notifier callback for the current thread/context. This allows code running
    in this context to receive notifications about local fallback events.

    Args:
        callback: The function to be called upon a fallback event.
    """
    _notifier.set(callback)


def notify_fallback(notice: Dict[str, Any], log_unheard: bool = False) -> None:
    """
    Informs the current listener (if one is set) that a call was answered locally.

    Args:
        notice: A dictionary containing details about the fallback event.
        log_unheard: If True and no listener is set, prints a warning message to output.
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
    """
    Generates a user-friendly string describing a local fallback event.

    Args:
        notice: The dictionary containing fallback details.

    Returns:
        A formatted string suitable for user display.
    """
    where = notice.get("host") or _t("label.this_machine")
    text = (_t("label.brain_server_unreachable", notice=notice.get('relay') or 'The Brain Server', notice1=notice.get('model'), where=where))
    if notice.get("trimmed"):
        text += (" " + _t("label.context_trimmed", notice=notice['trimmed']))
    return text


def estimate_tokens(messages: List[Dict[str, Any]]) -> int:
    """
    Estimates the token count for a list of messages.

    Args:
        messages: A list of message dictionaries.

    Returns:
        The estimated total token count.
    """
    return sum(len(m.get("content") or "") if isinstance(m.get("content"), str) else 1000 for m in messages) // 3


def fit_messages(messages: List[Dict[str, Any]], budget: int,
                 count: Callable[[List[Dict[str, Any]]], int] = estimate_tokens) -> tuple[List[Dict[str, Any]], int]:
    """
    Truncates a list of messages to fit within a specified token budget.

    System messages and the last message are prioritized. Older messages are dropped first.
    If the last message is still too long, it is truncated proportionally.

    Args:
        messages: The original list of messages.
        budget: The maximum allowed token count.
        count: A callable function used to count tokens for a list of messages.

    Returns:
        A tuple containing:
        - The truncated list of messages.
        - The total number of messages dropped.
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
    """Custom exception raised when a fallback setting cannot be applied (e.g., unknown or unloadable model)."""
    pass


def connect_failure(exc: BaseException) -> bool:
    """
    Determines if an exception indicates a complete failure to reach the server (e.g., connection refused).

    Args:
        exc: The exception encountered during the connection attempt.

    Returns:
        True if the exception signifies a connection failure, False otherwise.
    """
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
    """
    Converts various input types into a boolean value based on common string representations.

    Args:
        value: The value to parse (can be bool, string, etc.).

    Returns:
        The resulting boolean value.
    """
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "on", "yes", "enabled")


class RelayFallback:
    """
    Manages the logic for falling back to a local model when the primary Brain Server is unreachable.

    This class handles configuration, model loading/unloading, health probing, and tracking
    local usage statistics.
    """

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
        Initializes the RelayFallback mechanism.

        Args:
            config: The ProgramConfig object holding persistent settings.
            relay_url: The URL of the primary Brain Server.
            list_configs: A callable that returns a list of available local model configurations.
            load_model: A callable that loads a specific local model based on its key.
            probe: A callable that checks the Brain Server's health and returns a reason if down.
            clock: A function providing a monotonic time reference.
            model: An optional fixed model name to use, bypassing dynamic configuration.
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
        """
        Checks if the fallback mechanism is enabled.
        Returns True if a fixed model is set, or based on the configuration setting.
        """
        if self._fixed_model:
            return True
        return parse_bool(self.config.get(ProgramSetting.RELAY_FALLBACK_ENABLED, False))

    @property
    def model(self) -> str:
        """
        Returns the name of the model to use for fallback.
        Returns the fixed model if set, otherwise reads from configuration.
        """
        if self._fixed_model:
            return self._fixed_model
        return str(self.config.get(ProgramSetting.RELAY_FALLBACK_MODEL) or "").strip()

    def local_models(self) -> List[str]:
        """
        Retrieves a list of keys corresponding to local models that are configured and loadable.

        Returns:
            A list of model keys (strings).
        """
        try:
            return [c["key"] for c in self._list_configs() if c.get("loadable")]
        except Exception as e:
            func.error(_t("error.cannot_list_local_model_configs", e=e))
            return []

    def configure(self, enabled: Optional[bool] = None, model: Optional[str] = None) -> Dict[str, Any]:
        """
        Updates the fallback settings (enabled state and model selection) and persists them.

        If the enabled state changes or the model changes, the currently loaded local model is unloaded.

        Args:
            enabled: Optional boolean to set the enabled state.
            model: Optional string specifying the desired local model key.

        Returns:
            A dictionary containing the current status of the fallback settings.

        Raises:
            FallbackError: If the specified model is invalid or if enabling without selecting a model.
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
        """
        Returns the current operational status of the RelayFallback module.

        Returns:
            A dictionary containing configuration and runtime status details.
        """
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
        """
        Checks the Brain Server health via the configured probe.

        Returns:
            A string describing why the server is unreachable, or None if the server is reachable or fallback is disabled.
        """
        if not self.enabled or not self.model:
            return None
        try:
            return self._probe()
        except Exception as e:  # a broken probe must never stop the relay call
            func.debug(f"RelayFallback: probe failed: {e}")
            return None

    def local_model(self):
        """
        Retrieves the local fallback model instance. Loads it if it hasn't been loaded or if the
        configured model has changed.

        Returns:
            The loaded local LLM instance.

        Raises:
            FallbackError: If the model cannot be loaded.
        """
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
        """
        Records that a call was successfully answered by the local fallback model.

        This updates usage statistics and logs the event.

        Args:
            reason: A string describing why the Brain Server was deemed unreachable.
        """
        self.calls += 1
        self._last_used = self._clock()
        self.last = {"at": datetime.now().isoformat(timespec="seconds"), "model": self.loaded_key or self.model,
                     "reason": reason}
        func.out(_t("warn.brain_server_unreachable_local_answer", relay_url=self.relay_url, reason=reason, last=self.last['model']), level="WARNING")

    def touch(self) -> None:
        """
        Updates the last used timestamp, preventing idle unloading.
        """
        self._last_used = self._clock()

    # --- unload --------------------------------------------------------------------------

    def unload(self) -> Optional[str]:
        """
        Unloads the currently loaded local model, releasing resources.

        Returns:
            The key of the unloaded model, or None if no model was loaded.
        """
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
        """
        Calculates the idle timeout duration in seconds based on configuration.

        Returns:
            The configured idle timeout in seconds, defaulting to 10 minutes if not set or invalid.
        """
        value = self.config.get(ProgramSetting.SERVER_IDLE_UNLOAD_MINUTES)
        try:
            minutes = float(value) if value not in (None, "") and not isinstance(value, bool) \
                else self.IDLE_UNLOAD_DEFAULT_MINUTES
        except (TypeError, ValueError):
            minutes = self.IDLE_UNLOAD_DEFAULT_MINUTES
        return max(0.0, minutes * 60.0)

    def unload_if_idle(self, idle_seconds: Optional[float] = None) -> Optional[str]:
        """
        Checks if the loaded model has been idle for longer than the configured limit and unloads it if necessary.

        Args:
            idle_seconds: Optional override for the idle timeout duration.

        Returns:
            The key of the unloaded model, or None.
        """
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
        """
        Starts a background thread responsible for periodically checking and unloading the local model if it becomes idle.
        """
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
        """
        Stops the idle unloading thread and unloads the local model immediately.
        """
        self._idle_stop.set()
        self.unload()

    # --- defaults ------------------------------------------------------------------------

    def _default_probe(self) -> Optional[str]:
        """
        Default implementation for probing the Brain Server's health endpoint.

        Uses httpx to check /api/health. Returns a string describing the failure
        if connection or HTTP status indicates the server is down, otherwise None.
        """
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
        """
        Default implementation to scan the system for all available local model configurations.

        It iterates through model configuration files, checks if they are loadable (i.e., not 'jarvis'),
        and returns a list of dictionaries containing the key and loadable status.

        Returns:
            A list of configuration dictionaries.
        """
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
        """
        Default implementation to load a specific local model using the ModelOrchestrator.

        Args:
            key: The configuration key of the model to load.

        Returns:
            The loaded LLM instance.
        """
        from ai.services.model_orchestrator import ModelOrchestrator
        orchestrator = ModelOrchestrator(self.config)
        llm = orchestrator.load(model_config_name=key, system_prompt="", raise_errors=True, gpu_fallback=True)
        llm.intercept_tools = False  # inference only, like the hub's own model
        return llm