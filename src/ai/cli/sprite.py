"""``ai sprite``: pixel-art sprite sheets from the Brain Server's image models."""
import os
from typing import Optional

from ai.cli.base import add_command

NAME = "sprite"
HELP = "Generate pixel-art sprite tables, walk sheets or single sprites"
DESCRIPTION = """The Brain Server draws the sprite (FLUX.2 klein with a pixel-art LoRA); this machine turns
it into real pixel art: k-centroid downscale to the art's pixel grid, transparent background,
reduced palette, and an Aseprite-style JSON with the frames and animations (Godot, Unity...).

  ai sprite "a knight in metal armor with a red plume"         4-direction walk sheet (4x4 frames of 32x32)
  ai sprite "a witch" --ref witch.png                         the same, for the character in an image
  ai sprite "a slime monster" --single --pixels 64            one 64x64 sprite
  ai sprite "a knight" -o out/knight --palette 16 --seed 7    out/knight.png, .json, @4x.png, -raw.png

  ai sprite "a young warrior with a sword" --table             side-view table: idle, run, attack, jump
  ai sprite "a warrior" --table --actions idle,walk,attack,hurt,die --mirror --cell 160 --height 120
  ai sprite "my hero" --table --ref hero.png                   the table for the character in an image

Walk sheet rows: walk down + arms up, walk left + jump left, walk right + jump right, walk up + lying.
Table: a base character is drawn first (or --ref), then every frame of every action from it, one pose
per image (4 per action, ~6 s each); frames share one scale, ground line and palette. Actions:
idle, walk, run, attack, jump, hurt, die. --mirror adds the rows facing left (tags <action>_left).
"""

DEFAULTS = {"sprite_command": False, "sprite_prompt": None, "sprite_output": None, "sprite_single": False,
            "sprite_ref": None, "sprite_pixels": None, "sprite_palette": 24, "sprite_preview": 4,
            "sprite_seed": None, "sprite_steps": None, "sprite_tolerance": 48.0, "sprite_server": None,
            "sprite_model": None, "sprite_force": False, "sprite_table": False, "sprite_actions": None,
            "sprite_cell": 128, "sprite_height": 100, "sprite_mirror": False}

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
    parser.add_argument("--table", dest="sprite_table", action="store_true",
                        help="Side-view sprite table: one row per action (see --actions)")
    parser.add_argument("--actions", dest="sprite_actions", metavar="LIST",
                        help="Table actions, comma separated (default idle,run,attack,jump)")
    parser.add_argument("--cell", dest="sprite_cell", type=int, metavar="N", help="Table frame size (default 128)")
    parser.add_argument("--height", dest="sprite_height", type=int, metavar="N",
                        help="Table: standing character height in pixels (default 100)")
    parser.add_argument("--mirror", dest="sprite_mirror", action="store_true",
                        help="Table: add the rows facing left")
    parser.add_argument("--ref", dest="sprite_ref", metavar="IMAGE",
                        help="Reference image of the character (walk sheet or table)")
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


TABLE_BASE_PROMPT = ("pixel art sprite, 32-bit detailed pixel art, side view of {prompt}, full body, standing idle "
                     "facing right, game asset, plain flat white background")
TABLE_FRAME_PROMPT = ("pixel art sprite, the same character from the image, same outfit, same colours, same weapon, "
                      "same proportions, {pose}, side view facing right, full body, game asset, plain flat white background")
TABLE_BASE_SIZE = 768
TABLE_FRAME_SIZE = 512


def table_actions(text: Optional[str]) -> list:
    from ai.core.images.sprites import ACTIONS, DEFAULT_TABLE_ACTIONS
    names = [a.strip().lower() for a in (text or ",".join(DEFAULT_TABLE_ACTIONS)).split(",") if a.strip()]
    unknown = [a for a in names if a not in ACTIONS]
    if unknown or not names:
        raise ValueError(f"Unknown action(s) {', '.join(unknown) or '(none)'}; use: {', '.join(ACTIONS)}.")
    return list(dict.fromkeys(names))


def run_table(args, endpoint: str, ref_b64: Optional[str], out, call) -> tuple:
    """
    Draws the table's frames on the server: the base character (unless ``ref_b64``), then one image
    per pose with the base as reference. Returns ``(base PNG bytes, {action: [PIL frames]}, seconds)``.
    """
    import base64
    import io
    import time
    from PIL import Image
    from ai.cli.image import GENERATE_TIMEOUT
    from ai.core.images.sprites import ACTIONS

    actions = table_actions(args.sprite_actions)
    url = f"{endpoint}/api/v1/images/generations"
    model = args.sprite_model or SINGLE_MODEL
    seed = args.sprite_seed if args.sprite_seed is not None else int(time.time()) % 100000
    common = {"model": model, "raw_prompt": True, "steps": args.sprite_steps,
              "on_busy": "force" if args.sprite_force else None}
    common = {k: v for k, v in common.items() if v is not None}
    start = time.time()
    if ref_b64 is None:
        out("Drawing the base character (the first image also loads the model)...")
        result = call("POST", url, {**common, "prompt": TABLE_BASE_PROMPT.format(prompt=args.sprite_prompt),
                                    "width": TABLE_BASE_SIZE, "height": TABLE_BASE_SIZE, "seed": seed}, GENERATE_TIMEOUT)
        ref_b64 = result["data"][0]["b64_json"]
    frames = {}
    total = sum(len(ACTIONS[a]) for a in actions)
    done = 0
    for action in actions:
        frames[action] = []
        for index, pose in enumerate(ACTIONS[action]):
            done += 1
            out(f"  {action} {index + 1}/{len(ACTIONS[action])}  ({done}/{total})")
            result = call("POST", url, {**common, "prompt": TABLE_FRAME_PROMPT.format(pose=pose),
                                        "width": TABLE_FRAME_SIZE, "height": TABLE_FRAME_SIZE,
                                        "seed": seed + done, "ref_images": [ref_b64]}, GENERATE_TIMEOUT)
            frames[action].append(Image.open(io.BytesIO(base64.b64decode(result["data"][0]["b64_json"]))).convert("RGB"))
    return base64.b64decode(ref_b64), frames, time.time() - start


def write_table(args, base_png: bytes, frames: dict, out) -> list:
    """Assembles the table and writes BASE.png, BASE.json, BASE@2x.png, BASE.gif and BASE-raw/."""
    import json
    from ai.core.images import sprites

    sheet, layout = sprites.assemble_table(frames, cell=args.sprite_cell, height=args.sprite_height,
                                           colors=args.sprite_palette, tolerance=args.sprite_tolerance)
    if args.sprite_mirror:
        sheet, layout = sprites.mirror_rows(sheet, layout)
    base = args.sprite_output or slug(args.sprite_prompt)
    raw_dir = f"{base}-raw"
    os.makedirs(raw_dir, exist_ok=True)
    with open(os.path.join(raw_dir, "base.png"), "wb") as f:
        f.write(base_png)
    for action, images in frames.items():
        for index, image in enumerate(images):
            image.save(os.path.join(raw_dir, f"{action}-{index}.png"))
    png = f"{base}.png"
    sheet.save(png)
    with open(f"{base}.json", "w", encoding="utf-8") as f:
        json.dump(sprites.aseprite_json(os.path.basename(png), sheet.size, layout, duration_ms=120), f, indent=2)
    written = [png, f"{base}.json"]
    preview = max(1, args.sprite_preview // 2) if args.sprite_preview else 0
    if preview > 1:
        sprites.upscale(sheet, preview).save(f"{base}@{preview}x.png")
        written.append(f"{base}@{preview}x.png")
    sprites.preview_gif(sheet, layout, f"{base}.gif", scale=max(1, preview))
    written += [f"{base}.gif", f"{raw_dir}/"]
    return written, sheet, layout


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
    if args.sprite_table:
        try:
            table_actions(args.sprite_actions)
            endpoint = server_endpoint(args.sprite_server)
            func.out(f"Sprite table on {endpoint}: {', '.join(table_actions(args.sprite_actions))}")
            base_png, frames, seconds = run_table(args, endpoint, ref_b64, func.out, _call)
        except (ServerControlError, ValueError) as e:
            func.error(str(e))
            sys.exit(1)
        palette_default = args.sprite_palette == DEFAULTS["sprite_palette"]
        if palette_default:
            args.sprite_palette = 32  # bigger frames need more shades
        if args.sprite_tolerance == DEFAULTS["sprite_tolerance"]:
            args.sprite_tolerance = 40.0
        written, sheet, layout = write_table(args, base_png, frames, func.out)
        func.out(f"{Color.GREEN}Saved {', '.join(written)}{Color.RESET}")
        func.out(f"{Color.DIM}table {sheet.size[0]}x{sheet.size[1]} · {layout.rows} rows x {layout.cols} frames of "
                 f"{args.sprite_cell}x{args.sprite_cell} · {sprites.count_colors(sheet)} colours · "
                 f"generate {seconds:.0f}s{Color.RESET}")
        sys.exit(0)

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
