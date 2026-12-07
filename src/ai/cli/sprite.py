"""``ai sprite``: pixel-art sprite sheets from the Brain Server's image models."""
import os
from typing import Optional

from ai.cli.base import add_command

NAME = "sprite"
HELP = "Generate pixel-art sprite sheets (walk cycles) or single sprites"
DESCRIPTION = """The Brain Server draws the sprite (FLUX.2 klein with a pixel-art LoRA); this machine turns
it into real pixel art: k-centroid downscale to the art's pixel grid, transparent background,
reduced palette, and an Aseprite-style JSON with the frames and animations (Godot, Unity...).

  ai sprite "a knight in metal armor with a red plume"         4-direction walk sheet (4x4 frames of 32x32)
  ai sprite "a witch" --ref witch.png                         the same, for the character in an image
  ai sprite "a slime monster" --single --pixels 64            one 64x64 sprite
  ai sprite "a knight" -o out/knight --palette 16 --seed 7    out/knight.png, .json, @4x.png, -raw.png

Walk sheet rows: walk down + arms up, walk left + jump left, walk right + jump right, walk up + lying.
"""

DEFAULTS = {"sprite_command": False, "sprite_prompt": None, "sprite_output": None, "sprite_single": False,
            "sprite_ref": None, "sprite_pixels": None, "sprite_palette": 24, "sprite_preview": 4,
            "sprite_seed": None, "sprite_steps": None, "sprite_tolerance": 48.0, "sprite_server": None,
            "sprite_model": None, "sprite_force": False}

LEGACY = {}

WALK_MODEL = "images/sprite-walk"
SINGLE_MODEL = "images/pixel-art"
WALK_BLOCK = 4  # the 4-walk LoRA draws 32x32 frames at 512x512: 4 screen pixels per art pixel


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage='%(prog)s "DESCRIPTION" [OPTIONS]')
    parser.set_defaults(sprite_command=True)
    parser.add_argument("sprite_prompt", metavar="DESCRIPTION", help="The character (or object, with --single)")
    parser.add_argument("-o", "--output", dest="sprite_output", metavar="BASE",
                        help="Output base name (default: from the description); writes BASE.png, BASE.json, "
                             "BASE@Nx.png and BASE-raw.png")
    parser.add_argument("--single", dest="sprite_single", action="store_true",
                        help="One sprite instead of a walk sheet")
    parser.add_argument("--ref", dest="sprite_ref", metavar="IMAGE",
                        help="Reference image of the character (walk sheet)")
    parser.add_argument("--pixels", dest="sprite_pixels", type=int, metavar="N",
                        help="Single sprite size in art pixels (default 64)")
    parser.add_argument("--palette", dest="sprite_palette", type=int, metavar="N",
                        help="Maximum colours (default 24; 0 keeps them all)")
    parser.add_argument("--preview", dest="sprite_preview", type=int, metavar="N",
                        help="Also write an N-times enlarged preview (default 4; 0 for none)")
    parser.add_argument("--tolerance", dest="sprite_tolerance", type=float,
                        help="How close to the background colour a pixel must be to turn transparent (default 48)")
    parser.add_argument("--seed", dest="sprite_seed", type=int, help="Seed, for repeatable results")
    parser.add_argument("--steps", dest="sprite_steps", type=int, help="Sampling steps (default: the model's)")
    parser.add_argument("--model", dest="sprite_model", metavar="NAME", help="Image model config to use instead")
    parser.add_argument("--force", dest="sprite_force", action="store_true",
                        help="Cancel what the chat model is doing instead of waiting for it")
    parser.add_argument("--server", dest="sprite_server", metavar="PORT|URL",
                        help="Server to use: a local server's port, or any server's URL")


def add_legacy(parser):
    pass


def slug(text: str, limit: int = 40) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")
    while "--" in out:
        out = out.replace("--", "-")
    return out[:limit].strip("-") or "sprite"


def build_request(args, ref_b64: Optional[str]) -> dict:
    body = {"prompt": args.sprite_prompt, "model": args.sprite_model or (SINGLE_MODEL if args.sprite_single else WALK_MODEL),
            "seed": args.sprite_seed, "steps": args.sprite_steps,
            "on_busy": "force" if args.sprite_force else None}
    if ref_b64:
        body["ref_images"] = [ref_b64]
    return {k: v for k, v in body.items() if v is not None}


def sprite_command(prog, args, directory_manager) -> None:
    """``ai sprite``: generates on the server, post-processes here, writes the files, exits."""
    if not getattr(args, "sprite_command", False):
        return
    import base64
    import io
    import json
    import sys
    import time

    import ai.functions as func
    from ai.cli.image import GENERATE_TIMEOUT, _call, server_endpoint
    from ai.color import Color
    from ai.core.images import sprites
    from ai.services.server_control import ServerControlError
    from PIL import Image

    ref_b64 = None
    if args.sprite_ref:
        try:
            with open(args.sprite_ref, "rb") as f:
                ref_b64 = base64.b64encode(f.read()).decode("ascii")
        except OSError as e:
            func.error(f"Cannot read {args.sprite_ref}: {e}")
            sys.exit(2)
    try:
        endpoint = server_endpoint(args.sprite_server)
        func.out(f"Drawing on {endpoint} (the first sprite also loads the model)...")
        start = time.time()
        result = _call("POST", f"{endpoint}/api/v1/images/generations", build_request(args, ref_b64), GENERATE_TIMEOUT)
    except ServerControlError as e:
        func.error(str(e))
        sys.exit(1)

    raw = Image.open(io.BytesIO(base64.b64decode(result["data"][0]["b64_json"]))).convert("RGB")
    if args.sprite_single:
        layout = sprites.SINGLE
        pixels = args.sprite_pixels or 64
        block = max(1, raw.size[0] // pixels)
    else:
        layout = sprites.WALK4
        block = WALK_BLOCK
    sheet = sprites.make_sheet(raw, layout, block, colors=args.sprite_palette, tolerance=args.sprite_tolerance)

    base = args.sprite_output or slug(args.sprite_prompt)
    folder = os.path.dirname(base)
    if folder:
        os.makedirs(folder, exist_ok=True)
    png = f"{base}.png"
    sheet.save(png)
    raw.save(f"{base}-raw.png")
    with open(f"{base}.json", "w", encoding="utf-8") as f:
        json.dump(sprites.aseprite_json(os.path.basename(png), sheet.size, layout), f, indent=2)
    written = [png, f"{base}.json", f"{base}-raw.png"]
    if args.sprite_preview and args.sprite_preview > 1:
        preview = f"{base}@{args.sprite_preview}x.png"
        sprites.upscale(sheet, args.sprite_preview).save(preview)
        written.insert(1, preview)

    fw, fh = sheet.size[0] // layout.cols, sheet.size[1] // layout.rows
    func.out(f"{Color.GREEN}Saved {', '.join(written)}{Color.RESET}")
    func.out(f"{Color.DIM}{result.get('model')} · seed {result['data'][0].get('seed')} · sheet {sheet.size[0]}x{sheet.size[1]} · "
             f"{layout.rows * layout.cols} frame(s) of {fw}x{fh} · {sprites.count_colors(sheet)} colours · "
             f"total {time.time() - start:.1f}s{Color.RESET}")
    sys.exit(0)


MAINTENANCE = (sprite_command,)
