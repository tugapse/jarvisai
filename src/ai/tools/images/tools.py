"""Image tools: draw images on the Brain Server and save them in the project."""

import base64
import os
import threading
import time
from typing import Any, Dict, List, Optional

from ai.tools.base import ensure_list, resolve_path, run_root, sanitize_output_path, tool

GENERATE_TIMEOUT = 1800.0  # seconds: the first request downloads and loads the model
_GPU = threading.Lock()    # one image request at a time from this process: they share one GPU anyway


class ImageToolError(Exception):
    pass


def _setting(name: str) -> Optional[str]:
    try:
        from ai.config import ProgramConfig, ProgramSetting
        value = ProgramConfig.get_current().get(ProgramSetting[name])
    except Exception:
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None


def image_server() -> str:
    """
    The server that draws: IMAGES_SERVER, else the Brain Server of a relay (SERVER_RELAY_URL), else
    the local server. Raises ImageToolError when there is none, or when this is an agent run on the
    Brain Server itself (its run holds the GPU for its own model, so an image could never start).
    """
    explicit = _setting("IMAGES_SERVER")
    if explicit:
        return explicit.rstrip("/")
    relay = _setting("SERVER_RELAY_URL")
    if relay:
        return relay.rstrip("/")
    if run_root() is not None:
        raise ImageToolError(
            "Images cannot be drawn from an agent run on the Brain Server itself: the run holds the GPU "
            "for its own model. Run the agent from a client (ai agent, or the web through a relay), or set "
            "IMAGES_SERVER to another server.")
    from ai.cli.image import server_endpoint
    try:
        return server_endpoint(None)
    except Exception as e:
        raise ImageToolError(f"No image server: {e}. Start the server or set IMAGES_SERVER in config.json.")


def _post(url: str, body: dict) -> dict:
    from ai.cli.image import _call
    with _GPU:
        try:
            return _call("POST", url, body, GENERATE_TIMEOUT)
        except Exception as e:
            raise ImageToolError(str(e)) from e


def _read_image_b64(path: Any) -> str:
    full = resolve_path({"path": path})
    if not os.path.isfile(full):
        raise ImageToolError(f"Reference image not found: {path}")
    with open(full, "rb") as f:
        data = f.read()
    if not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8") or data[8:12] == b"WEBP"):
        raise ImageToolError(f"Not a PNG, JPEG or WebP image: {path}")
    return base64.b64encode(data).decode("ascii")


def _output_base(path: Any, default: str, extension: str = "") -> str:
    """The absolute output path (inside the project), without ``extension`` if it was given."""
    raw = str(path or "").strip() or default
    full = resolve_path({"path": raw})
    if extension and full.lower().endswith(extension):
        full = full[: -len(extension)]
    return full


def _int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    return int(value)


@tool
def generate_image(**kwargs) -> Dict[str, Any]:
    """
    Draw an image from a text description with the Brain Server's image model and save it as PNG in
    the project. Takes 10-30 seconds (longer the first time: the model loads). Describe the picture
    in English, concretely: subject, style, colours, lighting, composition.

    Args:
        prompt (string): What to draw.
        path (string, optional): Output PNG (e.g. '@ROOT/assets/fox.png'). Default: images/<prompt>.png.
        size (string, optional): 'WxH', 256 to 2048 per side, e.g. '1024x768'. Default: the model's (1024x1024).
        ref_images (list, optional): Up to 4 project images to use as references (same character, style,
            or the image to change, e.g. 'the same fox, now in a forest').
        model (string, optional): Image model config. Default 'images/z-image-turbo' (best quality);
            with ref_images 'images/flux2-klein-4b'.
        count (integer, optional): 1-4 images (files get -1, -2...).
        seed (integer, optional): For a repeatable result.
        negative_prompt (string, optional): What to avoid.

    Returns:
        status SUCCESS with files (@ROOT paths), model, seed and size, or status FAILED with error.
    """
    from ai.modules.images import slug
    prompt = str(kwargs.get("prompt") or kwargs.get("description") or "").strip()
    if not prompt:
        return {"status": "FAILED", "error": "No prompt provided."}
    try:
        refs = [_read_image_b64(p) for p in ensure_list(kwargs.get("ref_images") or kwargs.get("ref_paths") or [])]
        base = _output_base(kwargs.get("path"), f"images/{slug(prompt)}.png", ".png")
        body = {"prompt": prompt, "model": kwargs.get("model") or None, "size": kwargs.get("size") or None,
                "n": _int(kwargs.get("count")), "seed": _int(kwargs.get("seed")),
                "negative_prompt": kwargs.get("negative_prompt") or None, "ref_images": refs or None,
                "client": "agent"}
        body = {k: v for k, v in body.items() if v is not None}
        start = time.time()
        result = _post(f"{image_server()}/api/v1/images/generations", body)
    except (ImageToolError, ValueError, PermissionError) as e:
        return {"status": "FAILED", "error": str(e)}

    images = result.get("data") or []
    files: List[str] = []
    for index, image in enumerate(images, 1):
        path = f"{base}.png" if len(images) == 1 else f"{base}-{index}.png"
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(image["b64_json"]))
        files.append(sanitize_output_path(path))
    return {"status": "SUCCESS", "files": files, "model": result.get("model"),
            "seed": images[0].get("seed") if images else None,
            "size": f"{result.get('width')}x{result.get('height')}", "seconds": round(time.time() - start, 1)}
