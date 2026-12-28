"""Pure-Python FBX 7.4 binary and ASCII exporters for static 3D meshes."""

from ai.modules.mesh3d.fbx.ascii_writer import write_fbx_ascii
from ai.modules.mesh3d.fbx.binary_writer import write_fbx_binary
from ai.modules.mesh3d.fbx.scene_builder import build_fbx_nodes


def export_fbx_binary(scene_or_mesh, stem: str = "Model") -> bytes:
    """Exports a trimesh Scene or Trimesh to FBX 7.400 binary bytes."""
    return write_fbx_binary(build_fbx_nodes(scene_or_mesh, stem=stem))


def export_fbx_ascii(scene_or_mesh, stem: str = "Model") -> bytes:
    """Exports a trimesh Scene or Trimesh to FBX 7.400 ASCII UTF-8 bytes."""
    return write_fbx_ascii(build_fbx_nodes(scene_or_mesh, stem=stem))


__all__ = ["export_fbx_binary", "export_fbx_ascii", "build_fbx_nodes", "write_fbx_binary", "write_fbx_ascii"]
