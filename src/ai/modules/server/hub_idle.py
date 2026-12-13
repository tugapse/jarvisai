"""BrainHub's idle unload (SERVER_IDLE_UNLOAD_MINUTES): models nothing uses for a while are
unloaded, each on its own, by a background thread. Mixed into BrainHub."""

import threading
from typing import Optional

import ai.functions as func
from ai.config import ProgramSetting
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get("modules.server.hub_idle." + key, **kwargs)


class HubIdleMixin:
    """
    Provides methods for automatically unloading models that have been idle for a specified duration.

    This mixin manages the background thread responsible for checking model usage and freeing
    GPU memory when models are not in use.
    """

    IDLE_UNLOAD_DEFAULT_MINUTES = 10  # SERVER_IDLE_UNLOAD_MINUTES when unset
    IDLE_CHECK_SECONDS = 30.0         # how often the idle unloader looks

    def idle_unload_seconds(self) -> float:
        """
        Determines the idle time threshold in seconds after which a loaded model should be unloaded.

        If the system is running in relay mode, the threshold is 0 (never unload).
        It reads the setting from the configuration, defaulting to IDLE_UNLOAD_DEFAULT_MINUTES
        if the setting is missing, invalid, or if the configuration object is unavailable.

        Returns:
            The idle time threshold in seconds (0.0 if never to unload).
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
        Checks all managed models and the image engine to unload those that have been idle
        for at least the specified duration.

        Models currently in use, or those undergoing loading/swapping/knowledge building,
        are never unloaded.

        Args:
            idle_seconds: The specific idle time threshold in seconds to use. If None,
                          the value from idle_unload_seconds() is used.

        Returns:
            A string containing the keys of the unloaded models, joined by ", ", or None
            if no models were unloaded.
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
        """
        Ensures that default memory settings (like SERVER_IDLE_UNLOAD_MINUTES) exist in the
        configuration file if they are missing, making them easily discoverable.

        This method only runs if the system is not in relay mode and the config object
        supports adding missing keys to the file.
        """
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
        Initiates the background thread responsible for periodically calling unload_if_idle.

        The thread runs at the interval defined by IDLE_CHECK_SECONDS, provided the idle
        unload time limit is greater than zero. It first ensures default settings are
        present in the configuration file.

        Returns:
            True if the background thread was successfully started, False otherwise.
        """
        self._write_default_settings()
        limit = self.idle_unload_seconds()
        if limit <= 0:
            return False
        if self._idle_thread and self._idle_thread.is_alive():
            return True
        self._idle_stop.clear()

        def loop():
            """The main loop executed by the background thread."""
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
        """
        Signals the background idle unloader thread to stop gracefully.

        If a fallback mechanism exists, it is also stopped.
        """
        self._idle_stop.set()
        if self.fallback is not None:
            self.fallback.stop()