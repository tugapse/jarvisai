"""
Sprite making, shared by ``ai sprite``, the agent tools and the Studio's server jobs.

The model draws (through ``draw``, a function that takes an ``/api/v1/images/generations`` body and
returns its answer), this module turns the drawings into real pixel art with ``sprites``:

  walk    one 4x4 sheet from ``images/sprite-walk`` (4-direction walk, 32x32 frames);
  single  one sprite from ``images/pixel-art``;
  table   side-view table: a base character (or the reference), then one image per pose of each
          action with the base as reference, assembled on one grid, ground line and palette.
  rig     skeleton animation: one drawing of the character (or the reference) gives its colours,
          the description its parts (weapon, headwear, outfit...), and ``rig`` builds and poses it
          frame by frame: the same character in every frame, real poses for every weapon.

``draw`` hides where the model is: the CLI and the agent tools post over HTTP, the Brain Server
calls its hub directly. Nothing here reads arguments or writes to the terminal.
"""

import base64
import io
import json
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"core.images.sprite_jobs.{key}", **kwargs)


MODES = ("walk", "single", "table", "rig")
WALK_MODEL = "images/sprite-walk"
SINGLE_MODEL = "images/pixel-art"
WALK_BLOCK = 4  # the 4-walk LoRA draws 32x32 frames at 512x512: 4 screen pixels per art pixel

TABLE_BASE_PROMPT = ("pixel art sprite, 32-bit detailed pixel art, {prompt}, full body, strict side view profile "
                     "facing right, standing idle, the whole body and everything it carries clearly visible, "
                     "game asset, plain flat white background")
# Purely positive phrasing (FLUX.2-klein runs at cfg_scale=1.0, so negative words like "no extra
# swords" can erase the real item, while pinning items to the same side contradicts swinging poses
# and causes duplicate weapons). Never name a specific item (sword, shield) here.
TABLE_FRAME_PROMPT = ("pixel art sprite of the exact same character as in the reference image: {prompt}. "
                      "Strict side-view profile facing right, full body visible from head to boots, same outfit, "
                      "colours and proportions. Holding the exact single item from the reference image in one "
                      "hand, clearly visible, with the other hand empty unless the reference image shows a "
                      "second item. Pose: {pose}. Game asset, crisp pixel art, plain flat white background")
TABLE_BASE_SIZE = 768
TABLE_FRAME_SIZE = 512

DEFAULT_PALETTE = 24
DEFAULT_TABLE_PALETTE = 32  # bigger frames need more shades
DEFAULT_TOLERANCE = 48.0
DEFAULT_TABLE_TOLERANCE = 40.0
DEFAULT_PREVIEW = 4

Draw = Callable[[dict], dict]
Progress = Callable[[dict], None]


class SpriteCancelled(Exception):
    """Raised by ``draw`` (or a progress callback) to stop a sprite between two images."""


def table_actions(text) -> List[str]:
    """The table's actions from ``"idle,run"`` or a list; the default ones when empty. ValueError if unknown."""
    from ai.core.images.sprites import ACTIONS, DEFAULT_TABLE_ACTIONS
    if isinstance(text, (list, tuple)):
        names = [str(a).strip().lower() for a in text if str(a).strip()]
    else:
        names = [a.strip().lower() for a in str(text or "").split(",") if a.strip()]
    names = names or list(DEFAULT_TABLE_ACTIONS)
    unknown = [a for a in names if a not in ACTIONS]
    if unknown:
        raise ValueError(_t("error.unknown_action", unknown=", ".join(unknown), actions=", ".join(ACTIONS)))
    return list(dict.fromkeys(names))


def rig_actions(text) -> List[str]:
    """
    The rig's actions from ``"idle,walk"`` or a list; the default ones when empty. ValueError if
    unknown. The actions are the system's and the user's action files.
    """
    from ai.core.images.rig import available, default_actions
    library = available()
    known, defaults = list(library), default_actions(library)
    if isinstance(text, (list, tuple)):
        names = [str(a).strip().lower() for a in text if str(a).strip()]
    else:
        names = [a.strip().lower() for a in str(text or "").split(",") if a.strip()]
    names = names or list(defaults)
    unknown = [a for a in names if a not in known]
    if unknown:
        raise ValueError(_t("error.unknown_action", unknown=", ".join(unknown), actions=", ".join(known)))
    return list(dict.fromkeys(names))


def slug(text: str, limit: int = 40) -> str:
    """A file name from a description: ``"A red knight!"`` -> ``a-red-knight``."""
    out = "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")
    while "--" in out:
        out = out.replace("--", "-")
    return out[:limit].strip("-") or "sprite"


@dataclass
class SpriteSpec:
    """What to draw. ``None`` means the mode's default (see ``resolved``)."""
    prompt: str
    mode: str = "walk"
    ref_b64: Optional[str] = None       # the character to draw (walk, table: the base character)
    pixels: Optional[int] = None        # single: sprite size in art pixels (64)
    palette: Optional[int] = None       # colours (24; 32 for tables; 0 keeps them all)
    tolerance: Optional[float] = None   # background removal (48; 40 for tables)
    preview: Optional[int] = None       # enlarged preview scale (4; tables use half; 0 for none)
    seed: Optional[int] = None
    steps: Optional[int] = None
    model: Optional[str] = None
    base_model: Optional[str] = None     # table, rig: optional model for the base character (e.g. images/pixel-art-z)
    actions: Optional[List[str]] = None  # table, rig
    cell: int = 128                      # table frame size
    height: int = 100                    # table: standing height in art pixels
    mirror: bool = False                 # table, rig: add the rows facing left
    on_busy: Optional[str] = None        # wait | fail | force

    def check(self) -> "SpriteSpec":
        """Raises ValueError (a message for the user) for a spec that cannot be drawn."""
        if not str(self.prompt or "").strip():
            raise ValueError(_t("error.empty_prompt"))
        if self.mode not in MODES:
            raise ValueError(_t("error.unknown_mode", mode=self.mode, modes=", ".join(MODES)))
        if self.mode == "table":
            table_actions(self.actions)
            if not 32 <= int(self.cell) <= 512:
                raise ValueError(_t("error.cell_out_of_range"))
            if not 8 <= int(self.height) <= int(self.cell):
                raise ValueError(_t("error.height_out_of_range"))
        if self.mode == "rig":
            rig_actions(self.actions)
        if self.pixels is not None and not 8 <= int(self.pixels) <= 256:
            raise ValueError(_t("error.pixels_out_of_range"))
        if self.palette is not None and not (int(self.palette) == 0 or 2 <= int(self.palette) <= 256):
            raise ValueError(_t("error.palette_out_of_range"))
        if self.preview is not None and not 0 <= int(self.preview) <= 16:
            raise ValueError(_t("error.preview_out_of_range"))
        return self

    def resolved(self) -> "SpriteSpec":
        """A copy with every mode default filled in."""
        table = self.mode in ("table", "rig")
        actions = table_actions(self.actions) if self.mode == "table" else (
            rig_actions(self.actions) if self.mode == "rig" else None)
        return SpriteSpec(**{**self.__dict__,
                             "palette": self.palette if self.palette is not None else (DEFAULT_TABLE_PALETTE if table else DEFAULT_PALETTE),
                             "tolerance": self.tolerance if self.tolerance is not None else (DEFAULT_TABLE_TOLERANCE if table else DEFAULT_TOLERANCE),
                             "preview": self.preview if self.preview is not None else DEFAULT_PREVIEW,
                             "pixels": self.pixels or 64,
                             "model": self.model or (SINGLE_MODEL if self.mode in ("single", "table", "rig") else WALK_MODEL),
                             "actions": actions})

    def total_images(self) -> int:
        """How many images the model draws for this spec."""
        if self.mode == "rig":
            return 0 if self.ref_b64 else 1
        if self.mode != "table":
            return 1
        from ai.core.images.sprites import ACTIONS
        return (0 if self.ref_b64 else 1) + sum(len(ACTIONS[a]) for a in table_actions(self.actions))


@dataclass
class SpriteResult:
    spec: SpriteSpec
    sheet: object                       # PIL RGBA image
    layout: object                      # sprites.SheetLayout
    model: str = ""
    seed: Optional[int] = None
    seconds: float = 0.0
    raw: object = None                  # walk/single: the model's image
    base_png: Optional[bytes] = None    # table: the base character
    frames: Dict[str, list] = field(default_factory=dict)  # table: {action: [PIL images]}
    look: Optional[dict] = None         # rig: the character's parts and colours
    frame_ms: Dict[str, int] = field(default_factory=dict)  # rig: ms per frame of each tag

    @property
    def frame_size(self) -> tuple:
        return self.sheet.size[0] // self.layout.cols, self.sheet.size[1] // self.layout.rows

    def preview_scale(self) -> int:
        """The enlarged preview's scale (tables use half of ``preview``); 1 means none."""
        scale = int(self.spec.preview or 0)
        if self.spec.mode == "table":
            scale = max(1, scale // 2) if scale else 0
        return scale if scale > 1 else 1

    def files(self, base: str) -> Dict[str, bytes]:
        """
        Every output file, name -> bytes, names relative to the output folder:
        ``BASE.png`` (the sheet), ``BASE.json`` (Aseprite), ``BASE@Nx.png`` (preview),
        ``BASE.gif`` (animations, when there are several frames), ``BASE-raw.png`` (walk/single)
        or ``BASE-raw/`` (table: base and every frame).
        """
        from ai.core.images import sprites
        out: Dict[str, bytes] = {}
        png = f"{base}.png"
        out[png] = _png(self.sheet)
        duration = 120 if self.spec.mode in ("table", "rig") else 150
        data = sprites.aseprite_json(os.path.basename(png), self.sheet.size, self.layout, duration_ms=duration)
        for frame_name, frame in data["frames"].items():  # per-action timing (rig action files)
            tag = frame_name.rsplit(" ", 1)[0]
            if tag in self.frame_ms:
                frame["duration"] = self.frame_ms[tag]
        out[f"{base}.json"] = json.dumps(data, indent=2).encode("utf-8")
        scale = self.preview_scale()
        if scale > 1:
            out[f"{base}@{scale}x.png"] = _png(sprites.upscale(self.sheet, scale))
        if self.layout.rows * self.layout.cols > 1:
            buffer = io.BytesIO()
            sprites.preview_gif(self.sheet, self.layout, buffer, scale=max(1, scale), duration_ms=duration)
            out[f"{base}.gif"] = buffer.getvalue()
        if self.raw is not None:
            out[f"{base}-raw.png"] = _png(self.raw)
        if self.base_png:
            out[f"{base}-raw/base.png"] = self.base_png
        if self.look:
            out[f"{base}-look.json"] = json.dumps(self.look, indent=2).encode("utf-8")
        for action, images in self.frames.items():
            for index, image in enumerate(images):
                out[f"{base}-raw/{action}-{index}.png"] = _png(image)
        return out

    def summary(self) -> dict:
        """Plain facts about the result (JSON-ready)."""
        from ai.core.images import sprites
        fw, fh = self.frame_size
        return {"mode": self.spec.mode, "model": self.model, "seed": self.seed,
                "width": self.sheet.size[0], "height": self.sheet.size[1],
                "rows": self.layout.rows, "cols": self.layout.cols, "frame_width": fw, "frame_height": fh,
                "frames": self.layout.rows * self.layout.cols, "colors": sprites.count_colors(self.sheet),
                "animations": [name for name, _s, _e, _d in self.layout.tags],
                **({"parts": {k: self.look[k] for k in ("weapon", "shield", "headwear", "outfit", "ears", "beard")}}
                   if self.look else {}),
                "seconds": round(self.seconds, 1)}


def _png(image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _image(b64: str):
    from PIL import Image
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def make_sprite(spec: SpriteSpec, draw: Draw, progress: Optional[Progress] = None) -> SpriteResult:
    """
    Draws and assembles a sprite. ``progress`` gets ``{stage, done, total, action?, index?, count?}``
    before each image (stage ``base``, ``frame`` or ``draw``) and once with stage ``assemble``.

    Raises ValueError for a bad spec, SpriteCancelled when ``draw``/``progress`` cancels, and
    whatever ``draw`` raises for the server's errors.
    """
    spec = spec.check().resolved()
    report = progress or (lambda _event: None)
    start = time.time()
    if spec.mode == "table":
        result = _make_table(spec, draw, report)
    elif spec.mode == "rig":
        result = _make_rig(spec, draw, report)
    else:
        result = _make_sheet(spec, draw, report)
    result.seconds = time.time() - start
    return result


def _make_sheet(spec: SpriteSpec, draw: Draw, report: Progress) -> SpriteResult:
    from ai.core.images import sprites
    report({"stage": "draw", "done": 0, "total": 1})
    body = {"prompt": spec.prompt, "model": spec.model, "seed": spec.seed, "steps": spec.steps,
            "on_busy": spec.on_busy, "ref_images": [spec.ref_b64] if spec.ref_b64 else None}
    answer = draw({k: v for k, v in body.items() if v is not None})
    first = answer["data"][0]
    raw = _image(first["b64_json"])
    report({"stage": "assemble", "done": 1, "total": 1})
    if spec.mode == "single":
        layout = sprites.SINGLE
        block = max(1, raw.size[0] // int(spec.pixels))
    else:
        layout = sprites.WALK4
        block = WALK_BLOCK
    sheet = sprites.make_sheet(raw, layout, block, colors=spec.palette, tolerance=spec.tolerance)
    if spec.mode == "walk":
        # The LoRA often draws the walk-right row facing left too: the left row mirrored is always right.
        sheet = sprites.mirror_row(sheet, layout, source=1, target=2)
    return SpriteResult(spec=spec, sheet=sheet, layout=layout, model=answer.get("model") or spec.model,
                        seed=first.get("seed"), raw=raw)


def _make_rig(spec: SpriteSpec, draw: Draw, report: Progress) -> SpriteResult:
    from ai.core.images import rig, sprites
    seed = spec.seed if spec.seed is not None else int(time.time()) % 100000
    model = spec.model
    base_b64 = spec.ref_b64
    if not base_b64:
        report({"stage": "base", "done": 0, "total": 1})
        base_model = spec.base_model or spec.model
        body = {"model": base_model, "steps": spec.steps, "on_busy": spec.on_busy,
                "prompt": TABLE_BASE_PROMPT.format(prompt=spec.prompt),
                "width": TABLE_BASE_SIZE, "height": TABLE_BASE_SIZE, "seed": seed}
        if not spec.base_model:
            body["raw_prompt"] = True
        answer = draw({k: v for k, v in body.items() if v is not None})
        base_b64 = answer["data"][0]["b64_json"]
        model = answer.get("model") or model
        seed = answer["data"][0].get("seed", seed)
    report({"stage": "assemble", "done": spec.total_images(), "total": spec.total_images()})
    look = rig.look_from_description(spec.prompt)
    character = sprites.cut_out(_image(base_b64), spec.tolerance)
    if character is not None:
        look = rig.sample_colours(look, character, keep=rig.named_slots(spec.prompt))
    library = rig.available()
    sheet, tags, _counts = rig.render_actions(look, spec.actions, library)
    cols = sheet.size[0] // rig.CELL
    layout = sprites.SheetLayout(rows=len(tags), cols=cols, tags=tags)
    if spec.mirror:
        sheet, layout = sprites.mirror_rows(sheet, layout)
    if spec.palette:
        sheet = sprites.reduce_palette(sheet, spec.palette)
    frame_ms = {name: library[name].frame_ms for name in spec.actions}
    if spec.mirror:
        frame_ms.update({f"{name}_left": ms for name, ms in frame_ms.items()})
    return SpriteResult(spec=spec, sheet=sheet, layout=layout, model=model or "", seed=seed,
                        base_png=None if spec.ref_b64 else base64.b64decode(base_b64), look=look.to_dict(),
                        frame_ms=frame_ms)


def _make_table(spec: SpriteSpec, draw: Draw, report: Progress) -> SpriteResult:
    from ai.core.images import sprites
    seed = spec.seed if spec.seed is not None else int(time.time()) % 100000
    common = {"model": spec.model, "raw_prompt": True, "steps": spec.steps, "on_busy": spec.on_busy}
    common = {k: v for k, v in common.items() if v is not None}
    total = spec.total_images()
    done = 0
    ref_b64 = spec.ref_b64
    model = spec.model
    if not ref_b64:
        report({"stage": "base", "done": 0, "total": total})
        base_req = {**common, "prompt": TABLE_BASE_PROMPT.format(prompt=spec.prompt),
                    "width": TABLE_BASE_SIZE, "height": TABLE_BASE_SIZE, "seed": seed}
        if spec.base_model:
            base_req["model"] = spec.base_model
            base_req.pop("raw_prompt", None)  # let the base model's prompt_template (e.g. LoRA trigger) apply
        answer = draw(base_req)
        ref_b64 = answer["data"][0]["b64_json"]
        model = answer.get("model") or model
        done += 1
    frames: Dict[str, list] = {}
    for action_index, action in enumerate(spec.actions):
        poses = sprites.ACTIONS[action]
        frames[action] = []
        # One shared seed per action keeps the character's facing direction, proportions and weapon
        # locked across the action's 4 frames while the distinct pose prompts drive the motion.
        action_seed = seed + 1 + action_index * 10
        for index, pose in enumerate(poses):
            report({"stage": "frame", "action": action, "index": index, "count": len(poses),
                    "done": done, "total": total})
            answer = draw({**common, "prompt": TABLE_FRAME_PROMPT.format(prompt=spec.prompt, pose=pose),
                           "width": TABLE_FRAME_SIZE, "height": TABLE_FRAME_SIZE,
                           "seed": action_seed, "ref_images": [ref_b64]})
            model = answer.get("model") or model
            frames[action].append(_image(answer["data"][0]["b64_json"]))
            done += 1
    report({"stage": "assemble", "done": done, "total": total})
    sheet, layout = sprites.assemble_table(frames, cell=spec.cell, height=spec.height,
                                           colors=spec.palette, tolerance=spec.tolerance)
    if spec.mirror:
        sheet, layout = sprites.mirror_rows(sheet, layout)
    # The base is only kept when it was drawn: a reference is the caller's own image.
    return SpriteResult(spec=spec, sheet=sheet, layout=layout, model=model, seed=seed,
                        base_png=None if spec.ref_b64 else base64.b64decode(ref_b64), frames=frames)


def write_files(files: Dict[str, bytes], folder: str = "") -> List[str]:
    """Writes ``SpriteResult.files`` under ``folder``; returns the paths (a raw folder once, as ``dir/``)."""
    written: List[str] = []
    folders = set()
    for name, data in files.items():
        path = os.path.join(folder, name) if folder else name
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        if "-raw/" in name:
            raw_dir = parent + "/"
            if raw_dir not in folders:
                folders.add(raw_dir)
                written.append(raw_dir)
        else:
            written.append(path)
    return written
