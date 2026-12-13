"""
BrainHub's model configs: what the server can load (local config files, or in relay mode the
Brain Server's models) and the ``jarvis`` client config a relay loads for one of them.
Mixed into BrainHub.
"""

from typing import Optional

import ai.functions as func
from ai.modules.server.exceptions import ModelNotFoundError
from ai.services.engine_manager import EngineManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localization key into a string using the LocaleService.

    Args:
        key: The localization key string.
        **kwargs: Additional keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get("modules.server.hub_configs." + key, **kwargs)


class HubConfigsMixin:
    """
    Provides methods for listing and managing model configurations, supporting both local
    file-based models and remote models served by a Brain Server via a relay.
    """

    RELAY_TIMEOUT = 5.0          # seconds for the Brain Server's model list / health
    RELAY_CACHE_SECONDS = 10.0   # the remote model list is reused this long
    RELAY_SESSION_FOLDER = "relay"  # where the Brain Server keeps the history of relayed calls

    @staticmethod
    def is_loadable(config_data: dict) -> bool:
        """
        Determines if a given configuration dictionary represents a chat model that the
        server can load directly.

        A model is loadable if its model_type is not 'jarvis' and it is not an image model.

        Args:
            config_data: A dictionary containing the model configuration.

        Returns:
            True if the config is a loadable chat model, False otherwise.
        """
        from ai.core.images.image_config import is_image_config
        return str(config_data.get("model_type", "")).lower() != "jarvis" and not is_image_config(config_data)

    @staticmethod
    def has_vision(config_data: dict) -> bool:
        """
        Checks if a model configuration supports vision capabilities (image reading).

        Vision is supported if the model type is 'gemini' or if it is a 'gguf' model
        that possesses a vision projector configuration.

        Args:
            config_data: A dictionary containing the model configuration.

        Returns:
            True if the model supports vision, False otherwise.
        """
        model_type = str(config_data.get("model_type", "")).lower()
        properties = config_data.get("model_properties") or {}
        return model_type == "gemini" or (model_type == "gguf" and bool(properties.get("mmproj_filename")))

    def list_model_configs(self, folder: Optional[str] = None) -> list:
        """
        Retrieves a comprehensive list of all known model configurations.

        If a relay URL is configured, it prioritizes remote (Brain Server) models first,
        followed by local models. If no relay is configured, only local models are returned.

        Args:
            folder: An optional subfolder path (e.g., "chat"). Only configs within this
                    folder are listed. Keys returned will maintain full path structure.

        Returns:
            A list of dictionaries, where each dictionary describes a model configuration.
            Each entry includes keys like 'key', 'origin' ('local' or 'brain'),
            'model_name', 'model_type', 'vision', and 'loadable'.
        """
        prefix = ""
        if folder:
            prefix = folder.strip().replace("\\", "/").strip("/").lower()
            prefix = f"{prefix}/" if prefix else ""
        local = self._local_model_configs(prefix)
        if not self.relay_url:
            return local
        remote = [dict(c, origin="brain") for c in self._remote_model_configs()
                  if not prefix or c["key"].startswith(prefix)]
        return remote + [dict(c, loadable=False) for c in local]

    def _local_model_configs(self, prefix: str = "") -> list:
        """
        Scans this machine's local configuration files (user and system folders)
        under the specified prefix and compiles their metadata.

        Args:
            prefix: The directory prefix to filter local configuration files by.

        Returns:
            A list of dictionaries, each representing a local model configuration.
        """
        from ai.modules.server.services import model_configs
        configs = []
        for key, path in self.orchestrator.list_config_files().items():
            if prefix and not key.lower().startswith(prefix):
                continue
            entry = {"key": key.lower(), "origin": "local", "model_name": key, "model_type": "", "loadable": False,
                     "vision": False, "n_ctx": None, "max_new_tokens": None}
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
                if entry["model_type"].lower() == "jarvis" and properties.get("server_model"):
                    entry["server_model"] = str(properties["server_model"])
            except Exception as e:
                entry["error"] = str(e)
            configs.append(entry)
        return configs

    def _relay_get(self, path: str, params: Optional[dict] = None):
        """
        Performs a GET request to the configured relay URL.

        Args:
            path: The API endpoint path relative to the relay URL.
            params: Optional dictionary of query parameters to send with the request.

        Returns:
            The JSON response body from the relay server.

        Raises:
            httpx.HTTPStatusError: If the response status code indicates an error.
        """
        import httpx
        response = httpx.get(f"{self.relay_url}{path}", params=params, timeout=self.RELAY_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def relay_health(self) -> dict:
        """
        Checks the health status of the connected Brain Server by calling its /api/health endpoint.

        Returns:
            A dictionary containing the health status response from the server.

        Raises:
            Any exception raised by _relay_get if the network or HTTP request fails.
        """
        return self._relay_get("/api/health")

    def _remote_model_configs(self, refresh: bool = False) -> list:
        """
        Fetches the list of model configurations from the Brain Server, utilizing a cache
        if the cache is fresh.

        Args:
            refresh: If True, forces a fresh API call to the Brain Server, ignoring the cache.

        Returns:
            A list of dictionaries representing the remote model configurations. Returns an
            empty list if the Brain Server is unreachable or the request fails.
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
        Provides a list containing a single fallback model configuration if the Brain Server
        is unreachable. This allows clients to continue making requests locally until
        the server connection is restored.

        Returns:
            A list containing the fallback model configuration, or an empty list if
            the fallback mechanism is disabled or misconfigured.
        """
        fallback = self.fallback
        if fallback is None or not fallback.enabled or not fallback.model:
            return []
        return [{"key": self.model_key(fallback.model), "model_name": fallback.model, "model_type": "jarvis",
                 "loadable": True, "vision": False, "fallback": True, "n_ctx": None, "max_new_tokens": None}]

    def _relay_config(self, key: str, on_busy: str) -> dict:
        """
        Constructs a specific configuration dictionary for a 'jarvis' client model that
        routes inference requests to the Brain Server for the given key.

        Args:
            key: The model key identifying the desired remote model on the Brain Server.
            on_busy: A string indicating how to handle the model when it is busy.

        Returns:
            A dictionary containing the necessary properties for the client to connect to the remote model.

        Raises:
            ModelNotFoundError: If the Brain Server does not have a loadable model matching the key,
                                or if the listing failed and the model cannot be assumed available.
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
        Retrieves a list of model keys that are currently loadable by the server.

        This list is filtered to include only models marked as loadable, regardless of
        whether they are local or remote.

        Returns:
            A sorted list of model keys (e.g., "small", "agents/lite") that can be requested.
        """
        return [c["key"] for c in self.list_model_configs() if c["loadable"]]