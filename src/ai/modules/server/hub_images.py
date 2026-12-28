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
    return LocaleService.get_instance().get("modules.server.hub_images." + key, **kwargs)


class HubImagesMixin:
    """Loads the image model (sd_cpp) on demand and runs image requests on it."""

    def _wait_for_images(self, key: str, on_busy: str) -> None:
        """``_wait_until_free`` for the image model's requests."""
        engine = self.image_engine
        self._wait_until_free([engine.key], key, on_busy,
                              in_use=lambda: self._image_jobs > 0,
                              cancel=engine.cancel,
                              usage=self._describe_image_usage)

    def _describe_image_usage(self) -> str:
        if self._image_jobs == 1:
            return _t("label.single_image_request")
        return _t("label.multiple_image_requests", _image_jobs=self._image_jobs)

    def _image_config(self, key: str):
        from ai.modules.images.image_config import ImageConfigError, ImageModelConfig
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
        from ai.modules.images.image_config import IMAGE_MODEL_TYPES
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
        from ai.modules.images.image_config import DEFAULT_IMAGE_MODEL, DEFAULT_REF_IMAGE_MODEL, build_job
        from ai.modules.images.sd_cpp_engine import ImageEngineError, SdCppImageEngine

        if self.relay_url:
            raise ModelLoadError(_t("error.relay_image_requests_not_supported"))
        from ai.entities.model_enums import ModelType
        if not EngineManager.is_engine_installed(ModelType.SD_CPP):
            raise ModelLoadError(_t("error.image_engine_not_installed"))
        default = DEFAULT_REF_IMAGE_MODEL if request.get("ref_images") else DEFAULT_IMAGE_MODEL
        key = self.model_key(model_id or default)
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
