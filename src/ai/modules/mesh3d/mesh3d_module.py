"""Optional 3D mesh generation module (active only when the mesh3d engine is installed)."""

from ai.entities.model_enums import EngineType
from ai.modules.base_module import BaseModule
from ai.services.engine_manager import EngineManager


def is_mesh3d_installed() -> bool:
    """Returns True when the optional ``mesh3d`` engine is installed in installed_engines.json."""
    return EngineManager.is_engine_installed(EngineType.MESH_3D)


class Mesh3DModule(BaseModule):
    """Lifecycle wrapper for the optional Hunyuan3D 3D mesh generation module."""

    def __init__(self, **kwargs):
        super().__init__("mesh3d", **kwargs)

    def initialize(self, *args, **kwargs):
        if not is_mesh3d_installed():
            return
        super().initialize(*args, **kwargs)
        self._instance = True
