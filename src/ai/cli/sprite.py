"""``ai sprite``: pixel-art sprite sheets from the Brain Server's image models."""
import os
from typing import Optional

from ai.cli.base import add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.sprite.{key}", **kwargs)


NAME = "sprite"
HELP = _t("help.sprite")
DESCRIPTION = (_t("description.sprite") + "\n")

DEFAULTS = {"sprite_command": False, "sprite_prompt": None, "sprite_output": None, "sprite_single": False,
            "sprite_ref": None, "sprite_pixels": None, "sprite_palette": 24, "sprite_preview": 4,
            "sprite_seed": None, "sprite_steps": None, "sprite_tolerance": 48.0, "sprite_server": None,
            "sprite_model": None, "sprite_base_model": None, "sprite_force": False, "sprite_table": False, "sprite_rig": False, "sprite_list_actions": False, "sprite_actions": None,
            "sprite_cell": 128, "sprite_height": 100, "sprite_mirror": False}

LEGACY = {}


from ai.core.images.sprite_jobs import rig_actions, slug, table_actions  # noqa: F401  (kept for older imports)


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage='%(prog)s "DESCRIPTION" [OPTIONS]')
    parser.set_defaults(sprite_command=True)
    parser.add_argument("sprite_prompt", metavar="DESCRIPTION", nargs="?", help=_t("question.sprite_prompt"))
    parser.add_argument("--list-actions", dest="sprite_list_actions", action="store_true",
                        help=_t("help.sprite_list_actions"))
    parser.add_argument("-o", "--output", dest="sprite_output", metavar="BASE",
                        help=_t("label.output"))
    parser.add_argument("--single", dest="sprite_single", action="store_true",
                        help=_t("help.sprite_single"))
    parser.add_argument("--table", dest="sprite_table", action="store_true",
                        help=_t("help.sprite_table"))
    parser.add_argument("--rig", dest="sprite_rig", action="store_true",
                        help=_t("help.sprite_rig"))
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
    parser.add_argument("--base-model", dest="sprite_base_model", metavar="NAME", help=_t("help.sprite_base_model"))
    parser.add_argument("--force", dest="sprite_force", action="store_true",
                        help=_t("help.sprite_force"))
    parser.add_argument("--server", dest="sprite_server", metavar="PORT|URL",
                        help=_t("help.sprite_server"))


def add_legacy(parser):
    pass


def sprite_spec(args, ref_b64: Optional[str]):
    """The SpriteSpec for the command line (palette and tolerance: the mode's default when untouched)."""
    from ai.core.images.sprite_jobs import SpriteSpec
    mode = ("rig" if getattr(args, "sprite_rig", False) else "table" if args.sprite_table
            else "single" if args.sprite_single else "walk")
    palette = None if args.sprite_palette == DEFAULTS["sprite_palette"] else args.sprite_palette
    tolerance = None if args.sprite_tolerance == DEFAULTS["sprite_tolerance"] else args.sprite_tolerance
    actions = [a for a in (args.sprite_actions or "").split(",") if a.strip()] or None
    return SpriteSpec(prompt=args.sprite_prompt, mode=mode, ref_b64=ref_b64, pixels=args.sprite_pixels,
                      palette=palette, tolerance=tolerance, preview=args.sprite_preview,
                      seed=args.sprite_seed, steps=args.sprite_steps, model=args.sprite_model,
                      base_model=getattr(args, "sprite_base_model", None),
                      actions=actions, cell=args.sprite_cell, height=args.sprite_height,
                      mirror=args.sprite_mirror, on_busy="force" if args.sprite_force else None)


def _list_actions(out, Color) -> None:
    """``ai sprite --list-actions``: the rig's actions here (system and user files)."""
    from ai.core.images.rig import default_actions, load_actions
    from ai.core.images.rig.actions import user_dir
    library = load_actions()
    defaults = set(default_actions(library))
    for name, action in library.items():
        per_weapon = action.weapon_frames()
        weapons = f" [{', '.join(f'{w} {n}' for w, n in per_weapon.items())}]" if per_weapon else ""
        mark = "*" if name in defaults else " "
        out(f" {mark} {name:<12} {len(action.frames):>2} {_t('label.frames')}{weapons}  "
            f"{Color.DIM}{action.source}{Color.RESET}  {action.description}")
    out(_t("status.actions_folder", DIM=Color.DIM, folder=user_dir(), RESET=Color.RESET))
    for error in load_actions.errors:
        out(f"{Color.RED}{error}{Color.RESET}")


def _progress(out):
    """Prints a sprite's progress the way the command always did."""
    def report(event: dict) -> None:
        stage = event.get("stage")
        if stage == "base":
            out(_t("status.drawing_base"))
        elif stage == "frame":
            out(f"  {event['action']} {event['index'] + 1}/{event['count']}  ({event['done'] + 1}/{event['total']})")
    return report


def sprite_command(prog, args, directory_manager) -> None:
    """``ai sprite``: generates on the server, post-processes here, writes the files, exits."""
    if not getattr(args, "sprite_command", False):
        return
    import base64
    import sys

    import ai.functions as func
    from ai.cli.image import GENERATE_TIMEOUT, _call, server_endpoint
    from ai.color import Color
    from ai.core.images.sprite_jobs import make_sprite, write_files
    from ai.services.server_control import ServerControlError

    if getattr(args, "sprite_list_actions", False):
        _list_actions(func.out, Color)
        sys.exit(0)
    if not args.sprite_prompt:
        func.error(_t("error.no_description"))
        sys.exit(2)
    ref_b64 = None
    if args.sprite_ref:
        try:
            with open(args.sprite_ref, "rb") as f:
                ref_b64 = base64.b64encode(f.read()).decode("ascii")
        except OSError as e:
            func.error(_t("error.cannot_read_ref", sprite_ref=args.sprite_ref, e=e))
            sys.exit(2)
    spec = sprite_spec(args, ref_b64)
    try:
        spec.check()
        endpoint = server_endpoint(args.sprite_server)
        if spec.mode == "table":
            func.out(_t("status.table_on_endpoint", endpoint=endpoint, args=', '.join(table_actions(spec.actions))))
        elif spec.mode == "rig":
            func.out(_t("status.rig_on_endpoint", endpoint=endpoint, args=', '.join(rig_actions(spec.actions))))
        else:
            func.out(_t("status.drawing_single", endpoint=endpoint))
        url = f"{endpoint}/api/v1/images/generations"
        result = make_sprite(spec, lambda body: _call("POST", url, body, GENERATE_TIMEOUT), _progress(func.out))
    except (ServerControlError, ValueError) as e:
        func.error(str(e))
        sys.exit(1)

    written = write_files(result.files(args.sprite_output or slug(args.sprite_prompt)))
    info = result.summary()
    func.out(_t("status.saved_files", GREEN=Color.GREEN, written=', '.join(written), RESET=Color.RESET))
    if spec.mode == "rig":
        parts = info.get("parts", {})
        func.out(_t("status.rig_summary", DIM=Color.DIM, width=info["width"], height=info["height"], rows=info["rows"],
                    cols=info["cols"], cell=info["frame_width"], weapon=parts.get("weapon"), headwear=parts.get("headwear"),
                    outfit=parts.get("outfit"), seconds=result.seconds, RESET=Color.RESET))
    elif spec.mode == "table":
        func.out(_t("status.table_summary", DIM=Color.DIM, sheet=info["width"], sheet1=info["height"], rows=info["rows"],
                    cols=info["cols"], sprite_cell=result.spec.cell, sheet2=info["colors"], seconds=result.seconds, RESET=Color.RESET))
    else:
        func.out(_t("status.single_summary", DIM=Color.DIM, result=info["model"], result1=info["seed"], sheet=info["width"],
                    sheet1=info["height"], layout=info["frames"], fw=info["frame_width"], fh=info["frame_height"],
                    sheet2=info["colors"], start=result.seconds, RESET=Color.RESET))
    sys.exit(0)


MAINTENANCE = (sprite_command,)
