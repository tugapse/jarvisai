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
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image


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
    return reduce_palette(sheet, colors)


def upscale(image: Image.Image, factor: int) -> Image.Image:
    """Nearest-neighbour enlargement, for previews."""
    return image.resize((image.size[0] * factor, image.size[1] * factor), Image.Resampling.NEAREST)


def count_colors(image: Image.Image) -> int:
    rgba = np.asarray(image.convert("RGBA"))
    opaque = rgba[rgba[..., 3] > 0][:, :3]
    return len(np.unique(opaque, axis=0)) if len(opaque) else 0
