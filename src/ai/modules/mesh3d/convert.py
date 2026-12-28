"""On-demand 3D mesh format conversion from GLB to OBJ+MTL (.zip), STL, PLY, or glTF (.zip)."""

import os
import subprocess
import tempfile
from typing import Tuple

from ai.modules.mesh3d.models import find_3d_python
from ai.modules.mesh3d.runner import Mesh3DError

EXPORT_FORMATS = ("glb", "fbx", "fbx-ascii", "dae", "obj", "stl", "ply", "gltf")

_FORMAT_META = {
    "glb": ("glb", "model/gltf-binary"),
    "fbx": ("fbx", "application/octet-stream"),
    "fbx-ascii": ("ascii.fbx", "text/plain; charset=utf-8"),
    "dae": ("dae.zip", "application/zip"),
    "obj": ("obj.zip", "application/zip"),
    "stl": ("stl", "model/stl"),
    "ply": ("ply", "application/octet-stream"),
    "gltf": ("gltf.zip", "application/zip"),
}


def normalize_export_format(fmt: str) -> str:
    """Validates and normalizes a requested 3D export format."""
    cleaned = (fmt or "").strip().lower().lstrip(".")
    if cleaned not in _FORMAT_META:
        valid = ", ".join(EXPORT_FORMATS)
        raise ValueError(f"Unsupported 3D export format '{fmt}'. Supported: {valid}")
    return cleaned


def export_mesh3d_file(glb_path: str, fmt: str, stem: str = "model") -> Tuple[bytes, str, str]:
    """
    Converts ``glb_path`` to ``fmt`` and returns ``(bytes, download_filename, media_type)``.
    For ``glb``, reads ``glb_path`` directly without spawning a subprocess.
    """
    norm = normalize_export_format(fmt)
    ext, media_type = _FORMAT_META[norm]
    clean_stem = os.path.splitext(os.path.basename(stem or "model"))[0] or "model"
    filename = f"{clean_stem}.{ext}"

    if norm == "glb":
        with open(glb_path, "rb") as f:
            return f.read(), filename, media_type

    py = find_3d_python()
    if not py:
        raise Mesh3DError(
            "3D runtime is not installed on this server (cannot convert GLB to other formats)."
        )

    worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "convert_worker.py")
    with tempfile.TemporaryDirectory(prefix="jarvis-export-") as tmpdir:
        out_path = os.path.join(tmpdir, filename)
        res = subprocess.run(
            [py, worker, glb_path, norm, out_path, clean_stem],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if res.returncode != 0 or not os.path.isfile(out_path):
            detail = (res.stderr or res.stdout or "").strip()
            raise Mesh3DError(detail or f"3D export to {norm} failed (exit {res.returncode}).")
        with open(out_path, "rb") as f:
            return f.read(), filename, media_type
