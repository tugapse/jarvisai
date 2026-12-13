"""ai sprite: pixel-art sprite sheets from the Brain Server's image models."""
import os
from typing import Optional

from ai.cli.base import add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the translated string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.sprite.{key}", **kwargs)


NAME = "sprite"
HELP = _t("help.sprite")
DESCRIPTION = (_t("description.sprite") + "\n")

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
    """
    Registers the sprite command with the command parser.

    Args:
        subparsers: The subparsers object to register the command with.
        parent: The parent object (likely the main CLI parser).
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage='%(prog)s "DESCRIPTION" [OPTIONS]')
    parser.set_defaults(sprite_command=True)
    parser.add_argument("sprite_prompt", metavar="DESCRIPTION", help=_t("question.sprite_prompt"))
    parser.add_argument("-o", "--output", dest="sprite_output", metavar="BASE",
                        help=_t("label.output"))
    parser.add_argument("--single", dest="sprite_single", action="store_true",
                        help=_t("help.sprite_single"))
    parser.add_argument("--table", dest="sprite_table", action="store_true",
                        help=_t("help.sprite_table"))
    parser.add_argument("--actions", dest="sprite_actions", metavar="LIST",
                        help=_t("help.sprite_actions"))
    parser.add_argument("--cell", dest="sprite_cell", type=int, metavar="N", help=_t("help.sprite_cell"))
    parser.add_argument("--height", dest="sprite_height", type=int, metavar="N",
                        help=_t("help.sprite_height"))
    parser.add_argument("--mirror", dest="sprite_mirror", action="store_true",
                        help=_t("help.sprite_mirror"))
    parser.add_argument("--ref", dest="sprite_ref", metavar="IMAGE",
                        help=_t("help.sprite_ref"))
    parser.add_argument("--pixels", dest="sprite_pixels", type=int, metavar="N",
                        help=_t("help.sprite_pixels"))
    parser.add_argument("--palette", dest="sprite_palette", type=int, metavar="N",
                        help=_t("help.sprite_palette"))
    parser.add_argument("--preview", dest="sprite_preview", type=int, metavar="N",
                        help=_t("help.sprite_preview"))
    parser.add_argument("--tolerance", dest="sprite_tolerance", type=float,
                        help=_t("help.sprite_tolerance"))
    parser.add_argument("--seed", dest="sprite_seed", type=int, help=_t("help.sprite_seed"))
    parser.add_argument("--steps", dest="sprite_steps", type=int, help=_t("help.sprite_steps"))
    parser.add_argument("--model", dest="sprite_model", metavar="NAME", help=_t("help.sprite_model"))
    parser.add_argument("--force", dest="sprite_force", action="store_true",
                        help=_t("help.sprite_force"))
    parser.add_argument("--server", dest="sprite_server", metavar="PORT|URL",
                        help=_t("help.sprite_server"))


def add_legacy(parser):
    """
    Adds legacy sprite command options to the parser.

    Args:
        parser: The parser object to add legacy options to.
    """
    pass


def slug(text: str, limit: int = 40) -> str:
    """
    Converts a string into a URL-friendly slug.

    Args:
        text: The input string.
        limit: The maximum length of the resulting slug.

    Returns:
        The slugified string.
    """
    out = "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")
    while "--" in out:
        out = out.replace("--", "-")
    return out[:limit].strip("-") or "sprite"


def build_request(args, ref_b64: Optional[str]) -> dict:
    """
    Constructs the request body dictionary for the image generation service.

    Args:
        args: The parsed command-line arguments.
        ref_b64: Base64 encoded string of a reference image, if provided.

    Returns:
        A dictionary containing the parameters for the API request.
    """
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
    """
    Parses a comma-separated string of actions into a list of valid actions.

    Args:
        text: A string containing action names, separated by commas.

    Returns:
        A list of validated action names.

    Raises:
        ValueError: If any provided action is unknown or if the input is empty.
    """
    from ai.core.images.sprites import ACTIONS, DEFAULT_TABLE_ACTIONS
    names = [a.strip().lower() for a in (text or ",".join(DEFAULT_TABLE_ACTIONS)).split(",") if a.strip()]
    unknown = [a for a in names if a not in ACTIONS]
    if unknown or not names:
        raise ValueError(_t("error.unknown_action", unknown=', '.join(unknown) or '(none)', ACTIONS=', '.join(ACTIONS)))
    return list(dict.fromkeys(names))


def run_table(args, endpoint: str, ref_b64: Optional[str], out, call) -> tuple:
    """
    Draws the table's frames on the server: the base character (unless ``ref_b64``), then one image
    per pose with the base as reference. Returns ``(base PNG bytes, {action: [PIL frames]}, seconds)``.

    Args:
        args: The parsed command-line arguments.
        endpoint: The base URL endpoint for the image generation service.
        ref_b64: Base64 encoded string of the reference image.
        out: A function to output status messages.
        call: A function to make API calls to the server.

    Returns:
        A tuple containing:
        - base PNG bytes (bytes).
        - A dictionary mapping action names to lists of PIL Image objects (frames).
        - The total time taken for generation (float).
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
        out(_t("status.drawing_base"))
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
    """
    Assembles the table and writes BASE.png, BASE.json, BASE@2x.png, BASE.gif and BASE-raw/."""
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
    """
    Generates pixel-art sprites either as a single image or a full animation table on the server,
    and handles local file writing and post-processing.

    Args:
        prog: The program name.
        args: The parsed command-line arguments.
        directory_manager: The manager responsible for directory operations.
    """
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
            func.error(_t("error.cannot_read_ref", sprite_ref=args.sprite_ref, e=e))
            sys.exit(2)
    if args.sprite_table:
        try:
            table_actions(args.sprite_actions)
            endpoint = server_endpoint(args.sprite_server)
            func.out(_t("status.table_on_endpoint", endpoint=endpoint, args=', '.join(table_actions(args.sprite_actions))))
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
        func.out(_t("status.saved_files", GREEN=Color.GREEN, written=', '.join(written), RESET=Color.RESET))
        func.out(_t("status.table_summary", DIM=Color.DIM, sheet=sheet.size[0], sheet1=sheet.size[1], rows=layout.rows, cols=layout.cols, sprite_cell=args.sprite_cell, sheet2=sprites.count_colors(sheet), seconds=seconds, RESET=Color.RESET))
        sys.exit(0)

    try:
        endpoint = server_endpoint(args.sprite_server)
        func.out(_t("status.drawing_single", endpoint=endpoint))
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
    func.out(_t("status.saved_files", GREEN=Color.GREEN, written=', '.join(written), RESET=Color.RESET))
    func.out(_t("status.single_summary", DIM=Color.DIM, result=result.get('model'), result1=result['data'][0].get('seed'), sheet=sheet.size[0], sheet1=sheet.size[1], layout=layout.rows * layout.cols, fw=fw, fh=fh, sheet2=sprites.count_colors(sheet), start=time.time() - start, RESET=Color.RESET))
    sys.exit(0)


MAINTENANCE = (sprite_command,)