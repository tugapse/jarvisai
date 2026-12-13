"""
BrainHub's image generation: the image model takes the GPU instead of the chat models, never
beside them. Mixed into BrainHub; it uses the hub's lock, pool and wait helpers.
"""

from typing import Callable, Optional

import ai.functions as func
from ai.modules.server.exceptions import ModelLoadError, ModelNotFoundError
from ai.modules.server.model_pool import ON_BUSY_WAIT
from ai.services.engine_manager import EngineManager
from ai.services.locale_service import LocaleService
from ai.services.process_manager import ProcessManager


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string based on a key.

    Args:
        key: The localization key.
        **kwargs: Additional keyword arguments to format the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get("modules.server.hub_images." + key, **kwargs)


class HubImagesMixin:
    """
    Loads the image model (sd_cpp) on demand and runs image requests on it.

    This mixin manages the lifecycle of the image generation engine, ensuring
    GPU resources are managed correctly when swapping between different models
    or handling concurrent requests.
    """

    def _wait_for_images(self, key: str, on_busy: str) -> None:
        """
        Waits until the image model is free to process requests.

        Args:
            key: The key identifying the image model.
            on_busy: The string to use when reporting the model is busy.
        """
        engine = self.image_engine
        self._wait_until_free([engine.key], key, on_busy,
                              in_use=lambda: self._image_jobs > 0,
                              cancel=engine.cancel,
                              usage=self._describe_image_usage)

    def _describe_image_usage(self) -> str:
        """
        Describes the current usage count of image requests for localization.

        Returns:
            A localized string indicating single or multiple image requests.
        """
        if self._image_jobs == 1:
            return _t("label.single_image_request")
        return _t("label.multiple_image_requests", _image_jobs=self._image_jobs)

    def _image_config(self, key: str):
        """
        Loads and validates the configuration for a specific image model.

        Args:
            key: The key of the image model to configure.

        Returns:
            An ImageModelConfig object.

        Raises:
            ModelNotFoundError: If no configuration file is found for the key.
            ModelLoadError: If the configuration file is invalid or loading fails.
        """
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
        """
        Returns a list of all configured image models that use the sd_cpp type.

        Returns:
            A list of model configuration dictionaries.
        """
        from ai.core.images.image_config import IMAGE_MODEL_TYPES
        return [c for c in self.list_model_configs() if str(c.get("model_type", "")).lower() in IMAGE_MODEL_TYPES]

    def _unload_image(self) -> Optional[str]:
        """
        Stops the image model's worker, freeing its GPU memory.

        Returns:
            The key of the unloaded engine, or None if no engine was running.
        """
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
        Generates images using the specified image model.

        The image model and the LLM never share the GPU: a loaded LLM is unloaded first (waiting,
        refusing or cancelling its work per ``on_busy``, as a model swap does), and the next chat
        request unloads the image model again. Loading and generating run outside the hub lock;
        while they run the hub is busy, so no swap can pull the model away.

        Args:
            model_id: Optional identifier for the image model to use (defaults to DEFAULT_IMAGE_MODEL).
            request: Dictionary containing generation parameters (prompt, negative_prompt, n, size, etc.).
            on_busy: The string to use when reporting the model is busy.
            client: Identifier for the client making the request.
            on_progress: A callable function to receive loading/progress events from the worker.

        Returns:
            A dictionary containing generation results, including model key, images, dimensions, and timing.

        Raises:
            ModelNotFoundError: If the requested image model configuration is missing.
            ModelLoadError: If there is an issue loading or configuring the model.
            ModelBusyError: If the model is unavailable according to the busy strategy.
            ImageConfigError: If the input request parameters are invalid.
            ImageEngineError: If the underlying image worker fails during generation.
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