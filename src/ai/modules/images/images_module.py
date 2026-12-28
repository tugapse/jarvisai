"""Optional image generation module (active only when the sd_cpp engine is installed)."""

from ai.entities.model_enums import ModelType
from ai.modules.base_module import BaseModule
from ai.services.engine_manager import EngineManager


def is_images_installed() -> bool:
    """Returns True when the optional ``sd_cpp`` image engine is installed in installed_engines.json."""
    return EngineManager.is_engine_installed(ModelType.SD_CPP)


class ImagesModule(BaseModule):
    """Lifecycle wrapper for the optional stable-diffusion.cpp image generation module."""

    def __init__(self, **kwargs):
        super().__init__("images", **kwargs)

    def initialize(self, *args, **kwargs):
        if not is_images_installed():
            return
        super().initialize(*args, **kwargs)
        self._instance = True
