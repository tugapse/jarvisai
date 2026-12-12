"""
BrainHub's idle unload (SERVER_IDLE_UNLOAD_MINUTES): models nothing uses for a while are
unloaded, each on its own, by a background thread. Mixed into BrainHub.
"""

import threading
from typing import Optional

import ai.functions as func
from ai.config import ProgramSetting
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get("modules.server.hub_idle." + key, **kwargs)


class HubIdleMixin:
    """Frees GPU memory nothing uses: per chat model, and the image model."""

    IDLE_UNLOAD_DEFAULT_MINUTES = 10  # SERVER_IDLE_UNLOAD_MINUTES when unset
    IDLE_CHECK_SECONDS = 30.0         # how often the idle unloader looks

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
