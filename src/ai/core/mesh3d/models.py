"""Catalog of 3D mesh generation models and runtime discovery."""

import os
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Mesh3DModelSpec:
    """Configuration for a 3D shape-generation model."""

    key: str
    name: str
    description: str
    repo: str
    subfolder: str
    variant: Optional[str] = "fp16"
    default: bool = False
    default_steps: int = 30
    octree_resolution: int = 256
    max_faces: int = 30000
    supports_texture: bool = True
    vram_gb: float = 5.0
    repo_dir_name: str = "Hunyuan3D-2"
    staged_offload: bool = False


MODELS: tuple[Mesh3DModelSpec, ...] = (
    Mesh3DModelSpec(
        key="hunyuan3d-2mini",
        name="Hunyuan3D 2mini",
        description="Fast 3D mesh generation (~50s with texture, 30k faces)",
        repo="tencent/Hunyuan3D-2mini",
        subfolder="hunyuan3d-dit-v2-mini",
        variant="fp16",
        default=True,
        default_steps=30,
        octree_resolution=256,
        max_faces=30000,
        supports_texture=True,
        vram_gb=4.5,
        repo_dir_name="Hunyuan3D-2",
        staged_offload=False,
    ),
    Mesh3DModelSpec(
        key="hunyuan3d-2",
        name="Hunyuan3D 2.0",
        description="High-detail 1.1B 3D model (~2 min with texture, 40k faces)",
        repo="tencent/Hunyuan3D-2",
        subfolder="hunyuan3d-dit-v2-0",
        variant="fp16",
        default=False,
        default_steps=50,
        octree_resolution=320,
        max_faces=40000,
        supports_texture=True,
        vram_gb=5.7,
        repo_dir_name="Hunyuan3D-2",
        staged_offload=False,
    ),
    Mesh3DModelSpec(
        key="hunyuan3d-2.1",
        name="Hunyuan3D 2.1",
        description="MoE high-detail 3D model (~2.5 min with texture, 40k faces, staged offload)",
        repo="tencent/Hunyuan3D-2.1",
        subfolder="hunyuan3d-dit-v2-1",
        variant="fp16",
        default=False,
        default_steps=50,
        octree_resolution=320,
        max_faces=40000,
        supports_texture=True,
        vram_gb=7.0,
        repo_dir_name="Hunyuan3D-2.1",
        staged_offload=True,
    ),
)

MODEL_BY_KEY: Dict[str, Mesh3DModelSpec] = {m.key: m for m in MODELS}
DEFAULT_3D_MODEL = next(m.key for m in MODELS if m.default)


def find_3d_home() -> Optional[str]:
    """Locates the directory holding the isolated 3D runtime (.venv + Hunyuan3D repos)."""
    candidates = []
    env_home = os.environ.get("JARVIS_3D_HOME", "").strip()
    if env_home:
        candidates.append(os.path.expanduser(env_home))
    candidates.extend([
        os.path.expanduser("~/.local/share/jarvis-3d"),
        os.path.expanduser("~/test-3d"),
    ])
    for path in candidates:
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, ".venv", "bin", "python")):
            return path
    return None


def find_3d_python() -> Optional[str]:
    """Returns the Python executable of the isolated 3D environment, or None."""
    env_py = os.environ.get("JARVIS_3D_PYTHON", "").strip()
    if env_py:
        expanded = os.path.expanduser(env_py)
        if os.path.isfile(expanded):
            return expanded
    home = find_3d_home()
    if home:
        py = os.path.join(home, ".venv", "bin", "python")
        if os.path.isfile(py):
            return py
    return None


def get_3d_model(key: Optional[str]) -> Mesh3DModelSpec:
    """Resolves a 3D model key (defaulting to DEFAULT_3D_MODEL) or raises ValueError."""
    wanted = (key or "").strip() or DEFAULT_3D_MODEL
    spec = MODEL_BY_KEY.get(wanted)
    if spec is None:
        valid = ", ".join(m.key for m in MODELS)
        raise ValueError(f"Unknown 3D model '{wanted}'. Available: {valid}")
    return spec


def list_3d_models() -> List[dict]:
    """Returns the full list of 3D models with availability on this host."""
    home = find_3d_home()
    has_python = find_3d_python() is not None
    out: List[dict] = []
    for spec in MODELS:
        repo_ok = bool(home and os.path.isdir(os.path.join(home, spec.repo_dir_name)))
        out.append({
            "key": spec.key,
            "name": spec.name,
            "description": spec.description,
            "default": spec.default,
            "default_steps": spec.default_steps,
            "octree_resolution": spec.octree_resolution,
            "max_faces": spec.max_faces,
            "supports_texture": spec.supports_texture,
            "vram_gb": spec.vram_gb,
            "available": bool(has_python and repo_ok),
        })
    return out
