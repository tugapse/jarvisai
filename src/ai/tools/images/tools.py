"""Image tools: draw images and pixel-art sprites on the Brain Server and save them in the project."""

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
    from ai.core.images.sprite_jobs import slug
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


@tool
def make_sprite(**kwargs) -> Dict[str, Any]:
    """
    Make a pixel-art game sprite with the Brain Server's image models: real pixels, transparent
    background, reduced palette, an Aseprite JSON (frames and animation tags, which Godot, Unity and
    Phaser import) and a preview. Saved in the project.

    Modes:
      walk   (default) 4x4 top-down sheet of 32x32 frames: walk down/left/right/up, arms up, jumps, lying. ~30 s.
      single one sprite (pixels sets its size). ~10 s.
      table  side-view animation table, one row per action, 128x128 frames. ~6 s per frame (4 per action).
      rig    skeleton animation, 64x64 frames: one drawing gives the colours, the description the parts
             (weapon: bow, sword, staff or none; shield; hood, hat, helmet or bandana; robe, armor or tunic;
             elf ears; beard), and every frame is posed from the same parts, so the character never
             changes and attacks fit the weapon (a bow is drawn and loosed, a staff casts). ~10 s.

    Args:
        description (string): The character or object, e.g. 'a knight in silver armor with a red plume'.
        mode (string, optional): 'walk', 'single', 'table' or 'rig'.
        path (string, optional): Output base name (e.g. '@ROOT/assets/knight'): writes knight.png, knight.json,
            a preview and the raw drawing(s). Default: sprites/<description>.
        actions (list, optional): table: any of idle, walk, run, attack, jump, hurt, die. Default idle, run, attack, jump.
            rig: any of idle, walk, run, attack, jump, hurt. Default idle, walk, attack, jump.
        mirror (boolean, optional): table or rig: also add every row facing left.
        ref_image (string, optional): A project image of the character to draw (walk, table or rig).
        pixels (integer, optional): single: sprite size in pixels (default 64).
        palette (integer, optional): Maximum colours (default 24; 32 for tables).
        seed (integer, optional): For a repeatable result.

    Returns:
        status SUCCESS with files (@ROOT paths), frames, frame size, animations and colours, or status FAILED with error.
    """
    from ai.core.images.sprite_jobs import SpriteSpec, make_sprite as draw_sprite, slug, write_files
    description = str(kwargs.get("description") or kwargs.get("prompt") or "").strip()
    if not description:
        return {"status": "FAILED", "error": "No description provided."}
    try:
        ref = kwargs.get("ref_image") or kwargs.get("ref_path")
        actions = kwargs.get("actions")
        if isinstance(actions, str):
            actions = [a for a in actions.split(",") if a.strip()]
        spec = SpriteSpec(prompt=description, mode=str(kwargs.get("mode") or "walk").strip().lower(),
                          ref_b64=_read_image_b64(ref) if ref else None, pixels=_int(kwargs.get("pixels")),
                          palette=_int(kwargs.get("palette")), seed=_int(kwargs.get("seed")),
                          actions=actions or None, mirror=bool(kwargs.get("mirror")))
        spec.check()
        base = _output_base(kwargs.get("path"), f"sprites/{slug(description)}", ".png")
        url = f"{image_server()}/api/v1/images/generations"
        result = draw_sprite(spec, lambda body: _post(url, {**body, "client": "agent"}))
        written = write_files(result.files(os.path.basename(base)), os.path.dirname(base))
    except (ImageToolError, ValueError, PermissionError) as e:
        return {"status": "FAILED", "error": str(e)}
    summary = result.summary()
    return {"status": "SUCCESS", "files": [sanitize_output_path(p.rstrip("/")) + ("/" if p.endswith("/") else "")
                                           for p in written],
            "mode": summary["mode"], "sheet": f"{summary['width']}x{summary['height']}",
            "frames": summary["frames"], "frame_size": f"{summary['frame_width']}x{summary['frame_height']}",
            "animations": summary["animations"], "colors": summary["colors"], "seed": summary["seed"],
            "seconds": summary["seconds"]}
