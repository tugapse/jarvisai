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
    return LocaleService.get_instance().get("modules.server.hub_configs." + key, **kwargs)


class HubConfigsMixin:
    """Lists model configs and builds relay client configs."""

    RELAY_TIMEOUT = 5.0          # seconds for the Brain Server's model list / health
    RELAY_CACHE_SECONDS = 10.0   # the remote model list is reused this long
    RELAY_SESSION_FOLDER = "relay"  # where the Brain Server keeps the history of relayed calls

    @staticmethod
    def is_loadable(config_data: dict) -> bool:
        """
        Whether a config is a chat model the server can load: any engine except ``jarvis`` (a client
        of this server) and image models (they go through generate_image).
        """
        from ai.modules.images.image_config import is_image_config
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
            Dicts: ``key`` (what a request sends as ``model``), ``origin``, ``source`` and
            ``has_default`` (see services/model_configs.py), ``model_name`` (display name),
            ``model_type``, ``vision`` (reads images) and ``loadable`` (False for ``jarvis`` client
            configs and for files that are not valid JSON, which also carry ``error``).
            ``origin`` is ``local`` for this machine's files, ``brain`` for the Brain Server's. A
            relay lists the Brain Server's models first (the ones it serves), then its own files,
            all ``loadable: false`` (it sends every request to the Brain Server); the same key may
            be in both.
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
        """This machine's config files (user and system folders) under ``prefix``, sorted by key."""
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
                from ai.modules.images.image_config import is_image_config, supports_ref_images
                if is_image_config(data):
                    entry["supports_ref_images"] = supports_ref_images(data)
                if entry["model_type"].lower() == "jarvis" and properties.get("server_model"):
                    entry["server_model"] = str(properties["server_model"])
            except Exception as e:
                entry["error"] = str(e)
            configs.append(entry)
        return configs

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
