"""Pixel-art sprites from diffusion output: no AI here, only Pillow and numpy.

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
    """
    Translates a locale key.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"core.images.sprites.{key}", **kwargs)


@dataclass
class SheetLayout:
    """
    Defines the layout and animation structure of a sprite sheet.

    Attributes:
        rows: The number of rows in the sprite sheet grid.
        cols: The number of columns in the sprite sheet grid.
        tags: A list of animation tags, where each tag specifies (name, start_index, end_index, direction).
        names: A dictionary mapping frame index to its specific name.
    """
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
    Performs K-centroid downscaling.

    Each ``block`` x ``block`` square is reduced to a single pixel, which is the mean
    color of the dominant cluster within that block. This helps maintain crisp edges
    instead of blurring them. The alpha channel is preserved using a majority vote.

    Args:
        image: The input PIL Image.
        block: The size of the block for downscaling.
        iterations: The number of iterations for the K-means clustering process.

    Returns:
        The pixelated PIL Image.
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
    """
    Determines the most common color present on the border of an RGB(A) array.

    The border pixels are coarsely binned (by dividing by 16), and the most frequent
    bin is chosen as the background color, which is then averaged from its members.

    Args:
        pixels: A numpy array representing the image pixels (RGBA).

    Returns:
        A numpy array representing the average background color (RGB).
    """
    border = np.concatenate([pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]])[:, :3].astype(np.int32)
    keys = [tuple(c // 16) for c in border]
    common = collections.Counter(keys).most_common(1)[0][0]
    members = np.array([c for c, k in zip(border, keys) if k == common])
    return members.mean(axis=0)


def remove_background(image: Image.Image, tolerance: float = 48.0) -> Image.Image:
    """
    Makes the background transparent using flood fill.

    It identifies the dominant background color from the image borders and then
    floods all connected pixels within the specified ``tolerance`` (RGB distance)
    of that background color, setting their alpha channel to 0.

    Args:
        image: The input PIL Image.
        tolerance: The maximum RGB distance allowed for a pixel to be considered background.

    Returns:
        The PIL Image with the background made transparent.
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
    """
    Reduces the color palette of opaque pixels to a maximum of ``colors``.

    Transparency is preserved. The reduction is performed using Median Cut quantization
    on the opaque pixels.

    Args:
        image: The input PIL Image.
        colors: The maximum number of colors to retain.

    Returns:
        The PIL Image with a reduced color palette.
    """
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
    """
    Crops the sprite sheet into individual frames based on the provided layout.

    Args:
        image: The complete sprite sheet image.
        layout: The SheetLayout defining rows and columns.

    Returns:
        A list of individual PIL Image frames.
    """
    width, height = image.size
    fw, fh = width // layout.cols, height // layout.rows
    return [image.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh))
            for r in range(layout.rows) for c in range(layout.cols)]


def aseprite_json(image_name: str, size: Tuple[int, int], layout: SheetLayout, duration_ms: int = 150) -> dict:
    """
    Generates an Aseprite-compatible JSON structure for sprite sheet animation.

    This dictionary describes the frame locations, names, and animation tags for external
    game engines.

    Args:
        image_name: The filename of the sprite sheet.
        size: The total width and height of the sprite sheet.
        layout: The SheetLayout defining frame positions and animation sequences.
        duration_ms: The duration (in milliseconds) each frame should display.

    Returns:
        A dictionary conforming to the Aseprite JSON format.
    """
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
    """
    Converts raw diffusion output into a pixel-perfect RGBA sprite sheet.

    This function orchestrates the entire sprite sheet generation pipeline:
    pixelation, background removal for each frame, assembly onto a grid, and final
    color palette reduction.

    Args:
        raw: The initial raw image output from the diffusion model.
        layout: The SheetLayout defining the grid structure.
        block: The block size used during the pixelation step.
        colors: The maximum number of colors to keep in the final sheet.
        tolerance: The RGB tolerance used during background removal.

    Returns:
        The final, processed RGBA sprite sheet image.
    """
    small = pixelate(raw, block)
    frames = [remove_background(frame, tolerance) for frame in frames_of(small, layout)]
    sheet = Image.new("RGBA", small.size, (0, 0, 0, 0))
    fw, fh = small.size[0] // layout.cols, small.size[1] // layout.rows
    for index, frame in enumerate(frames):
        r, c = divmod(index, layout.cols)
        sheet.paste(frame, (c * fw, r * fh))
    return reduce_palette(sheet, colors)


def upscale(image: Image.Image, factor: int) -> Image.Image:
    """
    Enlarges the image using nearest-neighbor resampling, typically for previews.

    Args:
        image: The input PIL Image.
        factor: The scaling factor (e.g., 2 for 2x).

    Returns:
        The upscaled PIL Image.
    """
    return image.resize((image.size[0] * factor, image.size[1] * factor), Image.Resampling.NEAREST)


def count_colors(image: Image.Image) -> int:
    """
    Counts the number of unique colors present in the opaque pixels of an image.

    Args:
        image: The input PIL Image.

    Returns:
        The total count of unique opaque colors.
    """
    rgba = np.asarray(image.convert("RGBA"))
    opaque = rgba[rgba[..., 3] > 0][:, :3]
    return len(np.unique(opaque, axis=0)) if len(opaque) else 0


# --- sprite tables: one generated frame per pose, assembled on a grid ----------------------------

# Side-view poses per action, one image each. Precise poses keep the frames apart; vague ones
# ("running") come back as near copies of the reference.
ACTIONS: Dict[str, List[str]] = {
    "idle": ["standing relaxed, breathing in, chest slightly raised", "standing relaxed, neutral pose",
             "standing relaxed, breathing out, shoulders slightly lowered", "standing relaxed, neutral pose"],
    "walk": ["walking, left leg forward, right arm forward", "walking, legs together, passing pose",
             "walking, right leg forward, left arm forward", "walking, legs together, passing pose"],
    "run": ["sprinting, body leaning forward, left knee raised high, right leg pushing off behind",
            "sprinting, body leaning forward, both feet off the ground, legs spread wide in a long stride",
            "sprinting, body leaning forward, right knee raised high, left leg pushing off behind",
            "sprinting, body leaning forward, one foot touching the ground under the body"],
    "attack": ["holding the same weapon as in the image raised high behind the head, ready to strike",
               "swinging the same weapon as in the image down in front of the body, mid-swing",
               "thrusting the same weapon as in the image forward at chest height, lunging with the front leg bent",
               "pulling the same weapon as in the image back, half-way back to a guard stance"],
    "jump": ["crouching low with bent knees, about to jump", "jumping upward, knees pulled up, arms raised",
             "at the top of the jump in mid-air, legs tucked", "landing, knees bent, one hand down"],
    "hurt": ["recoiling backwards from a hit, head thrown back", "stumbling backwards, arms flailing",
             "regaining balance, leaning back", "standing again, hunched and hurt"],
    "die": ["hit hard, falling backwards", "falling, body tilted far back, feet leaving the ground",
            "lying on the back on the ground", "lying flat and still on the ground"],
}
DEFAULT_TABLE_ACTIONS = ("idle", "run", "attack", "jump")


def cut_out(image: Image.Image, tolerance: float = 40.0) -> Optional[Image.Image]:
    """
    Cuts out the character from an image, resulting in a transparent background.

    The image is first processed to remove the background, and then cropped tightly
    around the remaining opaque pixels.

    Args:
        image: The input PIL Image.
        tolerance: The tolerance used during background removal.

    Returns:
        The cropped PIL Image with transparency, or None if no opaque pixels remain.
    """
    rgba = remove_background(image, tolerance)
    box = rgba.getchannel("A").getbbox()
    return rgba.crop(box) if box else None


def _to_art(image: Image.Image, scale: float) -> Image.Image:
    """
    Converts screen pixels to art pixels.

    This involves two steps: first, k-centroid downscaling by the nearest whole block
    to approximate the art pixel, and second, resizing to the exact target art size.

    Args:
        image: The input PIL Image (screen pixels).
        scale: The scaling factor (e.g., 1/block_size).

    Returns:
        The resulting PIL Image in art pixel resolution.
    """
    small = pixelate(image, max(1, round(1 / scale)))
    target = (max(1, round(image.size[0] * scale)), max(1, round(image.size[1] * scale)))
    return small.resize(target, Image.Resampling.NEAREST)


def _anchor_x(frame: Image.Image) -> int:
    """
    Calculates the horizontal anchor point for character placement.

    This is determined by finding the mean horizontal position of the lower 40% of the
    character's pixels (representing the legs), ensuring that the character remains
    centered relative to its base, even if weapons or arms are swung.

    Args:
        frame: The character frame image.

    Returns:
        The calculated horizontal anchor X coordinate.
    """
    alpha = np.asarray(frame.getchannel("A")) > 0
    legs = alpha[int(alpha.shape[0] * 0.6):]
    cols = np.where((legs if legs.any() else alpha).any(0))[0]
    return int(cols.mean()) if len(cols) else frame.size[0] // 2


def assemble_table(actions: Dict[str, List[Image.Image]], cell: int = 128, height: int = 100,
                   colors: int = 32, tolerance: float = 40.0, ground: int = 4) -> Tuple[Image.Image, SheetLayout]:
    """
    Assembles a complete sprite sheet table from individual character frames.

    Each action forms a row. Frames are cut out, scaled to a consistent art height (based on the median height of the first action's frames),
    and placed onto a grid, respecting a common ground line. The final sheet is palette reduced.

    Args:
        actions: A dictionary mapping action names to lists of character frames (images).
        cell: The width and height of a single cell in the grid.
        height: The target art height for a standing pose.
        colors: The maximum number of colors for the final sheet.
        tolerance: The tolerance used when cutting out characters.
        ground: The number of pixels reserved for the ground line above the cell bottom.

    Returns:
        A tuple containing:
        - The assembled and processed sprite sheet (Image.Image).
        - The SheetLayout object describing the sheet's structure.

    Raises:
        ValueError: If no character frames are found across all actions.
    """
    cut = {name: [cut_out(frame, tolerance) for frame in frames] for name, frames in actions.items()}
    reference = [f for f in next(iter(cut.values())) if f is not None] or [f for fs in cut.values() for f in fs if f]
    if not reference:
        raise ValueError(_t("error.no_character_found"))
    scale = height / float(np.median([f.size[1] for f in reference]))
    cols = max(len(frames) for frames in actions.values())
    sheet = Image.new("RGBA", (cell * cols, cell * len(cut)), (0, 0, 0, 0))
    tags = []
    for r, (name, frames) in enumerate(cut.items()):
        tags.append((name, r * cols, r * cols + len(frames) - 1, "forward"))
        for c, frame in enumerate(frames):
            if frame is None:
                continue
            art = _to_art(frame, scale)
            if art.size[0] > cell or art.size[1] > cell - ground:  # a wide pose: shrink to fit the cell
                art.thumbnail((cell, cell - ground), Image.Resampling.NEAREST)
            x = c * cell + cell // 2 - _anchor_x(art)
            x = max(c * cell, min(x, (c + 1) * cell - art.size[0]))
            y = r * cell + cell - ground - art.size[1]
            sheet.alpha_composite(art, (x, y))
    return reduce_palette(sheet, colors), SheetLayout(rows=len(cut), cols=cols, tags=tags)


def mirror_rows(sheet: Image.Image, layout: SheetLayout, suffix: str = "_left") -> Tuple[Image.Image, SheetLayout]:
    """
    Creates a mirrored version of the sprite sheet by duplicating and flipping each row.

    A horizontally flipped copy of every row is appended below the original sheet,
    allowing for characters facing the opposite direction.

    Args:
        sheet: The original sprite sheet.
        layout: The layout of the original sheet.
        suffix: The suffix to append to the action names for the mirrored rows.

    Returns:
        A tuple containing:
        - The new, doubled sprite sheet image.
        - The updated SheetLayout including the mirrored tags.
    """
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


def preview_gif(sheet: Image.Image, layout: SheetLayout, path: str, scale: int = 2, duration_ms: int = 150,
                background=(40, 44, 52, 255)) -> None:
    """
    Generates a GIF preview of all defined animations playing side-by-side.

    Each animation tag is displayed in its own vertical slot, cycling through its frames
    at the specified duration.

    Args:
        sheet: The complete sprite sheet image.
        layout: The SheetLayout defining the animation tags.
        path: The file path where the resulting GIF will be saved.
        scale: The factor by which to upscale the preview frames.
        duration_ms: The display time for each frame in milliseconds.
        background: The background color (RGBA) for the GIF canvas.
    """
    fw, fh = sheet.size[0] // layout.cols, sheet.size[1] // layout.rows
    length = max(e - s + 1 for _n, s, e, _d in layout.tags)
    frames = []
    for step in range(length):
        canvas = Image.new("RGBA", (fw * len(layout.tags), fh), background)
        for slot, (_name, start, end, _direction) in enumerate(layout.tags):
            index = start + step % (end - start + 1)
            r, c = divmod(index, layout.cols)
            canvas.alpha_composite(sheet.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)), (slot * fw, 0))
        frames.append(upscale(canvas, scale).convert("P", palette=Image.Palette.ADAPTIVE))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=duration_ms, loop=0)