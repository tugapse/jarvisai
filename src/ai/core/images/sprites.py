"""
Pixel-art sprites from diffusion output: no AI here, only Pillow and numpy.

Diffusion models draw "fake" pixel art: every art pixel is a fuzzy block of screen pixels, the
background is a colour, not transparency, and the palette has thousands of shades. ``make_sheet``
turns that into a real sprite sheet:

  1. ``pixelate``: k-centroid downscale by the block size (each block becomes the mean colour of its
     dominant cluster, so edges stay crisp instead of blurring);
  2. ``remove_background``: flood fill from each frame's border through pixels close to the
     background colour (enclosed pixels of the same colour, such as white eyes, are kept);
  3. ``reduce_palette``: at most N colours over the opaque pixels;
  4. frames are cut on the grid, and an Aseprite-style JSON describes them (Godot, Unity, Phaser,
     LibGDX... import it).
"""

import collections
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"core.images.sprites.{key}", **kwargs)


@dataclass
class SheetLayout:
    """Where the frames are in the generated image and how they animate."""
    rows: int
    cols: int
    tags: List[Tuple[str, int, int, str]] = field(default_factory=list)  # (name, from, to, direction)
    names: Dict[int, str] = field(default_factory=dict)                 # frame index -> name


# The 4-walk LoRA's grid: per row 3 walking frames and one pose.
WALK4 = SheetLayout(rows=4, cols=4, tags=[
    ("walk_down", 0, 2, "pingpong"), ("arms_up", 3, 3, "forward"),
    ("walk_left", 4, 6, "pingpong"), ("jump_left", 7, 7, "forward"),
    ("walk_right", 8, 10, "pingpong"), ("jump_right", 11, 11, "forward"),
    ("walk_up", 12, 14, "pingpong"), ("lying", 15, 15, "forward"),
])
SINGLE = SheetLayout(rows=1, cols=1, tags=[("idle", 0, 0, "forward")])


def pixelate(image: Image.Image, block: int, iterations: int = 4) -> Image.Image:
    """
    K-centroid downscale: each ``block`` x ``block`` square becomes one pixel, the mean of the larger
    of two colour clusters in it. Keeps the alpha channel of RGBA images (majority vote).
    """
    if block <= 1:
        return image.copy()
    rgba = image.convert("RGBA")
    width, height = rgba.size
    out_w, out_h = width // block, height // block
    pixels = np.asarray(rgba, dtype=np.float32)[:out_h * block, :out_w * block]
    blocks = pixels.reshape(out_h, block, out_w, block, 4).transpose(0, 2, 1, 3, 4).reshape(out_h, out_w, block * block, 4)
    rgb = blocks[..., :3]
    # Two centroids per block, seeded with the darkest and the brightest pixel.
    luma = rgb.sum(axis=-1)
    idx = np.arange(out_h)[:, None], np.arange(out_w)[None, :]
    c0 = rgb[idx[0], idx[1], luma.argmin(axis=-1)]
    c1 = rgb[idx[0], idx[1], luma.argmax(axis=-1)]
    for _ in range(iterations):
        d0 = ((rgb - c0[:, :, None]) ** 2).sum(-1)
        d1 = ((rgb - c1[:, :, None]) ** 2).sum(-1)
        in1 = d1 < d0
        n1 = in1.sum(-1, keepdims=True)
        n0 = block * block - n1
        c1 = np.where(n1 > 0, (rgb * in1[..., None]).sum(2) / np.maximum(n1, 1), c1)
        c0 = np.where(n0 > 0, (rgb * ~in1[..., None]).sum(2) / np.maximum(n0, 1), c0)
    winner = np.where((in1.sum(-1) * 2 > block * block)[..., None], c1, c0)
    alpha = (blocks[..., 3] >= 128).mean(-1) >= 0.5
    out = np.dstack([winner, np.where(alpha, 255, 0)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def _background_color(pixels: np.ndarray) -> np.ndarray:
    """The most common colour on the border of an RGB(A) array (coarsely binned, then averaged)."""
    border = np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])[:, :3].astype(np.int32)
    keys = [tuple(c // 16) for c in border]
    common = collections.Counter(keys).most_common(1)[0][0]
    members = np.array([c for c, k in zip(border, keys) if k == common])
    return members.mean(axis=0)


def remove_background(image: Image.Image, tolerance: float = 48.0) -> Image.Image:
    """
    Makes the background transparent: a flood fill from every border pixel through pixels within
    ``tolerance`` (RGB distance) of the border's dominant colour.
    """
    rgba = np.array(image.convert("RGBA"))
    height, width = rgba.shape[:2]
    background = _background_color(rgba)
    close = np.sqrt(((rgba[..., :3].astype(np.float32) - background) ** 2).sum(-1)) <= tolerance
    seen = np.zeros((height, width), dtype=bool)
    queue = collections.deque()
    for x in range(width):
        queue.extend(((0, x), (height - 1, x)))
    for y in range(height):
        queue.extend(((y, 0), (y, width - 1)))
    while queue:
        y, x = queue.popleft()
        if seen[y, x] or not close[y, x]:
            continue
        seen[y, x] = True
        if y > 0:
            queue.append((y - 1, x))
        if y < height - 1:
            queue.append((y + 1, x))
        if x > 0:
            queue.append((y, x - 1))
        if x < width - 1:
            queue.append((y, x + 1))
    rgba[seen, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def reduce_palette(image: Image.Image, colors: int) -> Image.Image:
    """At most ``colors`` colours over the opaque pixels; transparency is kept as it is."""
    rgba = image.convert("RGBA")
    if colors <= 0:
        return rgba
    alpha = np.asarray(rgba)[..., 3]
    opaque = alpha > 0
    if not opaque.any():
        return rgba
    rgb = np.asarray(rgba)[..., :3]
    strip = Image.fromarray(rgb[opaque].reshape(1, -1, 3), "RGB")
    quantized = np.asarray(strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
                           .convert("RGB")).reshape(-1, 3)
    out = np.array(rgba)
    out[opaque, :3] = quantized
    return Image.fromarray(out, "RGBA")


def frames_of(image: Image.Image, layout: SheetLayout) -> List[Image.Image]:
    width, height = image.size
    fw, fh = width // layout.cols, height // layout.rows
    return [image.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh))
            for r in range(layout.rows) for c in range(layout.cols)]


def aseprite_json(image_name: str, size: Tuple[int, int], layout: SheetLayout, duration_ms: int = 150) -> dict:
    """Aseprite "hash" JSON: one rect per frame and the animation tags."""
    width, height = size
    fw, fh = width // layout.cols, height // layout.rows
    names = {}
    for name, start, end, _direction in layout.tags:
        for offset, index in enumerate(range(start, end + 1)):
            names[index] = f"{name} {offset}"
    names.update(layout.names)
    frames = {}
    for index in range(layout.rows * layout.cols):
        r, c = divmod(index, layout.cols)
        frames[names.get(index, f"frame {index}")] = {
            "frame": {"x": c * fw, "y": r * fh, "w": fw, "h": fh},
            "rotated": False, "trimmed": False,
            "spriteSourceSize": {"x": 0, "y": 0, "w": fw, "h": fh},
            "sourceSize": {"w": fw, "h": fh},
            "duration": duration_ms,
        }
    return {
        "frames": frames,
        "meta": {
            "app": "JARVIS ai sprite", "version": "1", "image": image_name, "format": "RGBA8888",
            "size": {"w": width, "h": height}, "scale": "1",
            "frameTags": [{"name": n, "from": s, "to": e, "direction": d} for n, s, e, d in layout.tags],
        },
    }


def make_sheet(raw: Image.Image, layout: SheetLayout, block: int, colors: int = 24,
               tolerance: float = 48.0) -> Image.Image:
    """Raw diffusion output -> pixel-perfect RGBA sheet (see the module docstring)."""
    small = pixelate(raw, block)
    frames = [remove_background(frame, tolerance) for frame in frames_of(small, layout)]
    sheet = Image.new("RGBA", small.size, (0, 0, 0, 0))
    fw, fh = small.size[0] // layout.cols, small.size[1] // layout.rows
    for index, frame in enumerate(frames):
        r, c = divmod(index, layout.cols)
        sheet.paste(frame, (c * fw, r * fh))
    return clean_art(reduce_palette(sheet, colors))


def upscale(image: Image.Image, factor: int) -> Image.Image:
    """Nearest-neighbour enlargement, for previews."""
    return image.resize((image.size[0] * factor, image.size[1] * factor), Image.Resampling.NEAREST)


def count_colors(image: Image.Image) -> int:
    rgba = np.asarray(image.convert("RGBA"))
    opaque = rgba[rgba[..., 3] > 0][:, :3]
    return len(np.unique(opaque, axis=0)) if len(opaque) else 0


# --- sprite tables: one generated frame per pose, assembled on a grid ----------------------------

# Side-view poses per action, one image each. Precise poses keep the frames apart; vague ones
# ("running") come back as near copies of the reference.
ACTIONS: Dict[str, List[str]] = {
    "idle": ["standing relaxed in side profile, neutral balanced stance",
             "standing relaxed in side profile, breathing in with chest slightly raised",
             "standing relaxed in side profile, shifting weight slightly forward",
             "standing relaxed in side profile, breathing out with shoulders slightly lowered"],
    "walk": ["walking contact pose: front leg stepping forward with heel down, back leg extended behind, torso upright, holding the item from the reference image clearly in one hand at waist height",
             "walking down pose: front knee slightly bent taking weight, back foot lifting off the ground, holding the item from the reference image clearly in one hand angled forward",
             "walking passing pose: back leg swinging forward past the standing leg with knee bent, holding the item from the reference image clearly in one hand",
             "walking up pose: pushing off the standing toe, front leg lifting forward for the next step, holding the item from the reference image clearly in one hand"],
    "run": ["running fast, contact pose: the front leg reaching far forward with the heel touching the ground, "
            "the back leg stretched straight behind, body leaning forward",
            "running fast, low pose: the front knee deeply bent with the foot flat under the body, the back knee "
            "bent with the heel kicked up high behind, body low and leaning forward",
            "running fast, passing pose: one knee raised high in front of the waist, the other leg straight under "
            "the body on tiptoe, body upright",
            "running fast, flight pose: both feet in the air, the front leg bent forward, the back leg trailing far "
            "behind, the body stretched forward in mid-stride, the weapon arm swinging back behind the body"],
    "attack": ["attack wind-up: torso coiled back, weight on the back leg, raising the single item from the "
               "reference image high above the shoulder ready to strike",
               "attack slash: body lunging forward, swinging the single item from the reference image downward "
               "in a wide arc in front of the body",
               "attack follow-through: front knee deeply bent, back leg stretched behind, extending the single "
               "item from the reference image far forward at chest height",
               "attack recovery: stepping back into a balanced side-view combat stance, pulling the single item "
               "from the reference image back to guard position"],
    "jump": ["jump anticipation: crouching low with both knees deeply bent, torso leaning forward, holding the "
             "item from the reference image low and ready in one hand",
             "jumping upward: launching off the ground, front knee raised high, back leg stretched down, strict "
             "side profile facing right, holding the item from the reference image clearly in one hand",
             "jump apex in mid-air: both legs tucked beneath the body at the highest point of the jump, strict "
             "side profile facing right, holding the item from the reference image clearly in one hand",
             "jump landing: touching down with knees bent to absorb impact, body leaning slightly forward, "
             "holding the item from the reference image clearly in one hand"],
    "hurt": ["recoiling backwards from a hit, head thrown back", "stumbling backwards, arms flailing",
             "regaining balance, leaning back", "standing again, hunched and hurt"],
    "die": ["hit hard, falling backwards", "falling, body tilted far back, feet leaving the ground",
            "lying on the back on the ground", "lying flat and still on the ground"],
}
DEFAULT_TABLE_ACTIONS = ("idle", "run", "attack", "jump")


def cut_out(image: Image.Image, tolerance: float = 40.0) -> Optional[Image.Image]:
    """Transparent background without its light fringe, cropped to the character (None when nothing is left)."""
    from ai.core.images.sprite_cleanup import enclosed_background, trim_halo
    background = _background_color(np.asarray(image.convert("RGBA")))
    pixels = np.array(remove_background(image, tolerance))
    thickness = max(3, round(min(pixels.shape[:2]) / 56))  # 9 on a 512 frame
    pixels[enclosed_background(pixels, background, thickness=thickness), 3] = 0
    rgba = Image.fromarray(trim_halo(pixels, background, tolerance * 1.5), "RGBA")
    box = rgba.getchannel("A").getbbox()
    return rgba.crop(box) if box else None


def _to_art(image: Image.Image, scale: float) -> Image.Image:
    """Screen pixels -> art pixels at exactly ``scale`` (see sprite_cleanup.downscale_exact)."""
    from ai.core.images.sprite_cleanup import downscale_exact
    target = (max(1, round(image.size[0] * scale)), max(1, round(image.size[1] * scale)))
    return downscale_exact(image, target, pixelate)


def clean_art(image: Image.Image) -> Image.Image:
    """Colour speckle and stray islands out of a palette-reduced sprite or sheet."""
    from ai.core.images.sprite_cleanup import despeckle, drop_specks
    return drop_specks(despeckle(image))


def _anchor_x(frame: Image.Image) -> int:
    """Horizontal anchor: median X of the torso band (25%..65% height), steadier than legs during jumps/lunges."""
    alpha = np.asarray(frame.getchannel("A")) > 0
    h = alpha.shape[0]
    torso = alpha[int(h * 0.25):int(h * 0.65)]
    _ys, xs = np.nonzero(torso if torso.any() else alpha)
    return int(np.median(xs)) if len(xs) else frame.size[0] // 2


# How high each frame of these actions is lifted, as a share of the cell's headroom.
LIFTS: Dict[str, List[float]] = {"jump": [0.0, 0.6, 1.0, 0.15]}
# Per-frame size correction (the model draws some poses bigger or smaller): at most this much.
SIZE_CORRECTION = (0.85, 1.2)


def _body_height(frame: Image.Image) -> int:
    """Rows with a real share of body (at least 15% of the widest row): a raised sword or a plume doesn't count."""
    rows = (np.asarray(frame.getchannel("A")) > 0).sum(1)
    solid = np.nonzero(rows >= max(1, rows.max() * 0.15))[0] if rows.size and rows.max() else []
    return int(solid[-1] - solid[0] + 1) if len(solid) else frame.size[1]


def _frame_scales(cut: Dict[str, List[Optional[Image.Image]]], scale: float) -> Dict[str, List[float]]:
    """
    Each frame's scale: the table's, corrected by how big the model drew the body in that frame
    against the first action's median, within SIZE_CORRECTION. The size is the mean of two cues that
    fail differently: the opaque area (shrinks when an item is missing) and the body height (shrinks
    when the pose crouches); one alone over-corrects.
    """
    def measures(frame):
        return float((np.asarray(frame.getchannel("A")) > 0).sum()) ** 0.5, float(_body_height(frame))
    first = [measures(f) for f in next(iter(cut.values())) if f is not None]
    if not first:
        return {name: [scale] * len(frames) for name, frames in cut.items()}
    area0, height0 = float(np.median([m[0] for m in first])), float(np.median([m[1] for m in first]))
    low, high = SIZE_CORRECTION
    out = {}
    for name, frames in cut.items():
        out[name] = []
        for frame in frames:
            if frame is None:
                out[name].append(scale)
                continue
            area, body = measures(frame)
            correction = ((area0 / max(area, 1.0)) * (height0 / max(body, 1.0))) ** 0.5
            out[name].append(scale * min(high, max(low, correction)))
    return out


def assemble_table(actions: Dict[str, List[Image.Image]], cell: int = 128, height: int = 100,
                   colors: int = 32, tolerance: float = 40.0, ground: int = 4) -> Tuple[Image.Image, SheetLayout]:
    """
    One row per action: every frame cut out, scaled so a standing pose is ``height`` art pixels tall
    (the median height of the first action's frames, idle by default) with a per-frame size
    correction, turned into real pixels, feet on a common ground line ``ground`` pixels above the
    cell bottom (jumps lifted, see LIFTS), centred on the legs, then one palette and a cleanup.
    Returns the sheet and its layout (tags = the actions).
    """
    cut = {name: [cut_out(frame, tolerance) for frame in frames] for name, frames in actions.items()}
    reference = [f for f in next(iter(cut.values())) if f is not None] or [f for fs in cut.values() for f in fs if f]
    if not reference:
        raise ValueError(_t("error.no_character_found"))
    scale = height / float(np.median([f.size[1] for f in reference]))
    scales = _frame_scales(cut, scale)
    cols = max(len(frames) for frames in actions.values())
    sheet = Image.new("RGBA", (cell * cols, cell * len(cut)), (0, 0, 0, 0))
    tags = []
    for r, (name, frames) in enumerate(cut.items()):
        tags.append((name, r * cols, r * cols + len(frames) - 1, "forward"))
        lifts = LIFTS.get(name, [])
        for c, frame in enumerate(frames):
            if frame is None:
                continue
            art = _to_art(frame, scales[name][c])
            if art.size[0] > cell or art.size[1] > cell - ground:  # a wide pose: shrink to fit the cell
                art.thumbnail((cell, cell - ground), Image.Resampling.NEAREST)
            x = c * cell + cell // 2 - _anchor_x(art)
            x = max(c * cell, min(x, (c + 1) * cell - art.size[0]))
            lift = round((cell - ground - art.size[1]) * (lifts[c] if c < len(lifts) else 0.0))
            y = r * cell + cell - ground - art.size[1] - max(0, lift)
            sheet.alpha_composite(art, (x, y))
    return clean_art(reduce_palette(sheet, colors)), SheetLayout(rows=len(cut), cols=cols, tags=tags)


def mirror_row(sheet: Image.Image, layout: SheetLayout, source: int, target: int) -> Image.Image:
    """Replaces row ``target`` with row ``source`` flipped (each frame on its own)."""
    fw, fh = sheet.size[0] // layout.cols, sheet.size[1] // layout.rows
    out = sheet.copy()
    for c in range(layout.cols):
        frame = sheet.crop((c * fw, source * fh, (c + 1) * fw, (source + 1) * fh)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        out.paste(frame, (c * fw, target * fh))
    return out


def mirror_rows(sheet: Image.Image, layout: SheetLayout, suffix: str = "_left") -> Tuple[Image.Image, SheetLayout]:
    """Adds a horizontally flipped copy of every row below the sheet (facing the other way)."""
    fw, fh = sheet.size[0] // layout.cols, sheet.size[1] // layout.rows
    out = Image.new("RGBA", (sheet.size[0], sheet.size[1] * 2), (0, 0, 0, 0))
    out.paste(sheet, (0, 0))
    for index in range(layout.rows * layout.cols):
        r, c = divmod(index, layout.cols)
        frame = sheet.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        out.paste(frame, (c * fw, (r + layout.rows) * fh))
    offset = layout.rows * layout.cols
    tags = list(layout.tags) + [(f"{n}{suffix}", s + offset, e + offset, d) for n, s, e, d in layout.tags]
    return out, SheetLayout(rows=layout.rows * 2, cols=layout.cols, tags=tags)


def tag_sequence(start: int, end: int, direction: str = "forward") -> List[int]:
    """The frames one loop of a tag plays: forward, reverse or pingpong (the ends not repeated)."""
    forward = list(range(start, end + 1))
    if direction == "reverse":
        return forward[::-1]
    if direction == "pingpong" and len(forward) > 2:
        return forward + forward[-2:0:-1]
    return forward


def preview_gif(sheet: Image.Image, layout: SheetLayout, path, scale: int = 2, duration_ms: int = 150,
                background=(40, 44, 52, 255)) -> None:
    """Every animation (tag) playing side by side, on a dark background."""
    fw, fh = sheet.size[0] // layout.cols, sheet.size[1] // layout.rows
    sequences = [tag_sequence(start, end, direction) for _name, start, end, direction in layout.tags]
    length = max(len(sequence) for sequence in sequences)
    frames = []
    for step in range(length):
        canvas = Image.new("RGBA", (fw * len(layout.tags), fh), background)
        for slot, sequence in enumerate(sequences):
            index = sequence[step % len(sequence)]
            r, c = divmod(index, layout.cols)
            canvas.alpha_composite(sheet.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)), (slot * fw, 0))
        frames.append(upscale(canvas, scale).convert("P", palette=Image.Palette.ADAPTIVE))
    frames[0].save(path, format="GIF", save_all=True, append_images=frames[1:], duration=duration_ms, loop=0)
