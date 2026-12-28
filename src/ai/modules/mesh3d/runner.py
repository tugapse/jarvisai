"""Subprocess runner for 3D mesh generation jobs on the Brain Server."""

import json
import os
import secrets
import subprocess
import tempfile
import threading
from typing import Callable, Optional

import ai.functions as func
from ai.modules.mesh3d.models import find_3d_home, find_3d_python, get_3d_model

_PROGRESS_PREFIX = "__PROGRESS__:"
_RESULT_PREFIX = "__RESULT__:"
_OOM_HINTS = ("out of memory", "cuda error: out of memory", "cublas_status_alloc_failed")


class Mesh3DError(RuntimeError):
    """Raised when 3D mesh generation cannot run or fails."""


class Mesh3DCancelled(Exception):
    """Raised when a running 3D job is cancelled."""


def _format_worker_error(returncode: int, stderr_lines: list[str]) -> str:
    joined = "\n".join(stderr_lines).strip()
    lower = joined.lower()
    if any(hint in lower for hint in _OOM_HINTS):
        return (
            "Out of GPU memory (VRAM) while generating the 3D model. "
            "Try Hunyuan3D 2mini or disable texture painting."
        )
    tail = "\n".join(line for line in stderr_lines[-12:] if line.strip())
    return tail or f"3D worker exited with code {returncode}"


def generate_mesh3d(
    image_bytes: bytes,
    model_key: Optional[str] = None,
    *,
    textured: bool = True,
    seed: Optional[int] = None,
    steps: Optional[int] = None,
    max_faces: Optional[int] = None,
    octree_resolution: Optional[int] = None,
    remove_bg: bool = True,
    guidance_scale: Optional[float] = None,
    on_progress: Optional[Callable[[dict], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
) -> dict:
    """
    Runs the isolated 3D worker subprocess on ``image_bytes`` and returns:
    ``{"glb": bytes, "preview": bytes, "model": str, "seed": int, "faces": int,
       "vertices": int, "textured": bool, "seconds": float, "shape_seconds": float,
       "paint_seconds": float}``.
    """
    spec = get_3d_model(model_key)
    py = find_3d_python()
    home = find_3d_home()
    if not py or not home:
        raise Mesh3DError(
            "3D runtime is not installed on this server (expected ~/.local/share/jarvis-3d/.venv or ~/test-3d/.venv)."
        )
    if not os.path.isdir(os.path.join(home, spec.repo_dir_name)):
        raise Mesh3DError(f"3D model repository '{spec.repo_dir_name}' is not installed under {home}.")

    actual_seed = int(seed) if seed is not None else secrets.randbelow(2**31 - 1)
    worker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py")

    with tempfile.TemporaryDirectory(prefix="jarvis-3d-") as tmpdir:
        in_path = os.path.join(tmpdir, "input.png")
        out_glb = os.path.join(tmpdir, "model.glb")
        out_preview = os.path.join(tmpdir, "preview.png")
        spec_path = os.path.join(tmpdir, "spec.json")

        with open(in_path, "wb") as f:
            f.write(image_bytes)

        job_spec = {
            "home": home,
            "repo": spec.repo,
            "subfolder": spec.subfolder,
            "variant": spec.variant,
            "repo_dir_name": spec.repo_dir_name,
            "staged_offload": spec.staged_offload,
            "input_image": in_path,
            "output_glb": out_glb,
            "output_preview": out_preview,
            "textured": bool(textured),
            "seed": actual_seed,
            "steps": int(steps) if steps is not None else spec.default_steps,
            "max_faces": int(max_faces) if max_faces is not None else spec.max_faces,
            "octree_resolution": int(octree_resolution) if octree_resolution is not None else spec.octree_resolution,
            "remove_bg": bool(remove_bg),
            "guidance_scale": float(guidance_scale) if guidance_scale is not None else None,
        }
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(job_spec, f)

        env = os.environ.copy()
        env["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        env["PYTHONUNBUFFERED"] = "1"

        proc = subprocess.Popen(
            [py, "-u", worker_script, spec_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

        stderr_lines: list[str] = []

        def _drain_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                stderr_lines.append(line.rstrip("\n"))

        err_thread = threading.Thread(target=_drain_stderr, daemon=True)
        err_thread.start()

        cancel_watcher_stop = threading.Event()

        def _watch_cancel() -> None:
            if not is_cancelled:
                return
            while not cancel_watcher_stop.wait(0.25):
                if is_cancelled():
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                    return

        cancel_thread = threading.Thread(target=_watch_cancel, daemon=True)
        cancel_thread.start()

        result_payload: Optional[dict] = None
        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if line.startswith(_PROGRESS_PREFIX):
                    try:
                        data = json.loads(line[len(_PROGRESS_PREFIX):])
                        if on_progress:
                            on_progress(data)
                    except ValueError:
                        pass
                elif line.startswith(_RESULT_PREFIX):
                    try:
                        result_payload = json.loads(line[len(_RESULT_PREFIX):])
                    except ValueError:
                        pass
            returncode = proc.wait()
        finally:
            cancel_watcher_stop.set()
            cancel_thread.join(timeout=1)
            err_thread.join(timeout=2)

        if is_cancelled and is_cancelled():
            raise Mesh3DCancelled()
        if returncode != 0 or not os.path.isfile(out_glb):
            msg = _format_worker_error(returncode, stderr_lines)
            func.debug(f"3D worker failed (rc={returncode}): {msg}")
            raise Mesh3DError(msg)

        with open(out_glb, "rb") as f:
            glb_bytes = f.read()
        preview_bytes = b""
        if os.path.isfile(out_preview):
            with open(out_preview, "rb") as f:
                preview_bytes = f.read()

        meta = result_payload or {}
        return {
            "glb": glb_bytes,
            "preview": preview_bytes or image_bytes,
            "model": spec.key,
            "seed": actual_seed,
            "faces": meta.get("faces", 0),
            "vertices": meta.get("vertices", 0),
            "textured": bool(meta.get("textured", textured)),
            "seconds": meta.get("seconds", 0.0),
            "shape_seconds": meta.get("shape_seconds", 0.0),
            "paint_seconds": meta.get("paint_seconds", 0.0),
        }
