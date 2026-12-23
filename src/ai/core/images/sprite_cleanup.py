"""
Cleanup passes for pixel-art sprites (numpy only): what turns a downscaled diffusion drawing into
clean pixels.

  ``despeckle``      colour speckle inside the sprite: a pixel whose colour no neighbour shares, close
                     in colour to what most of its neighbours share, takes that colour. Contrasting
                     one-pixel details (an eye, a highlight) are far in colour, so they stay.
  ``drop_specks``    tiny opaque islands (dust, a shadow blob) away from the character.
  ``enclosed_background``  at full resolution: background shut in by the character (between the
                     legs, inside a bow and its string), which a flood fill from the border can't reach.
  ``trim_halo``      at full resolution: edge pixels still close to the background colour (the light
                     fringe flood fill leaves around limbs) become transparent.
  ``downscale_exact``  screen pixels -> art pixels at an exact size, without nearest-neighbour
                     resizing (which doubles or drops whole rows and columns).
"""

from typing import Tuple

import numpy as np
from PIL import Image

# 8-neighbour offsets (dy, dx).
_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _shift(array: np.ndarray, dy: int, dx: int, fill) -> np.ndarray:
    """``array`` moved by (dy, dx): out[y, x] = array[y + dy, x + dx], ``fill`` outside."""
    out = np.full_like(array, fill)
    h, w = array.shape[:2]
    ys, yd = (slice(dy, h), slice(0, h - dy)) if dy >= 0 else (slice(0, h + dy), slice(-dy, h))
    xs, xd = (slice(dx, w), slice(0, w - dx)) if dx >= 0 else (slice(0, w + dx), slice(-dx, w))
    out[yd, xd] = array[ys, xs]
    return out


def despeckle(image: Image.Image, max_distance: float = 60.0, min_votes: int = 3, passes: int = 2) -> Image.Image:
    """
    Replaces colour speckle inside a sprite. A pixel changes when none of its 8 neighbours has its
    colour, at least ``min_votes`` opaque neighbours share one colour, and that colour is within
    ``max_distance`` (RGB) of its own. Transparency never changes.
    """
    rgba = np.array(image.convert("RGBA"))
    for _ in range(max(1, passes)):
        rgb = rgba[..., :3].astype(np.int32)
        opaque = rgba[..., 3] > 0
        code = np.where(opaque, (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2], -1)
        neighbours = np.stack([_shift(code, dy, dx, -1) for dy, dx in _NEIGHBOURS])  # (8, h, w)
        same = (neighbours == code[None]).any(0)
        # The most common neighbour colour and its count, by comparing the 8 neighbours with each other.
        votes = (neighbours[:, None] == neighbours[None, :]).sum(1)  # (8, h, w): how often each neighbour's colour occurs
        votes = np.where(neighbours >= 0, votes, 0)
        best = votes.argmax(0)
        mode = np.take_along_axis(neighbours, best[None], 0)[0]
        count = np.take_along_axis(votes, best[None], 0)[0]
        mode_rgb = np.stack([(mode >> 16) & 255, (mode >> 8) & 255, mode & 255], -1)
        distance = np.sqrt(((mode_rgb - rgb) ** 2).sum(-1))
        change = opaque & ~same & (count >= min_votes) & (mode >= 0) & (distance <= max_distance)
        if not change.any():
            break
        rgba[change, :3] = mode_rgb[change].astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def _components(mask: np.ndarray) -> Tuple[np.ndarray, int]:
    """8-connected labels of ``mask`` (0 = background) and how many there are."""
    labels = np.zeros(mask.shape, dtype=np.int32)
    count = 0
    h, w = mask.shape
    for y, x in zip(*np.nonzero(mask)):
        if labels[y, x]:
            continue
        count += 1
        stack = [(y, x)]
        labels[y, x] = count
        while stack:
            cy, cx = stack.pop()
            for dy, dx in _NEIGHBOURS:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not labels[ny, nx]:
                    labels[ny, nx] = count
                    stack.append((ny, nx))
    return labels, count


def drop_specks(image: Image.Image, min_pixels: int = 3, min_fraction: float = 0.02) -> Image.Image:
    """Makes transparent every opaque island smaller than ``min_pixels`` and ``min_fraction`` of the largest."""
    rgba = np.array(image.convert("RGBA"))
    mask = rgba[..., 3] > 0
    if not mask.any():
        return image.convert("RGBA")
    labels, count = _components(mask)
    if count <= 1:
        return Image.fromarray(rgba, "RGBA")
    sizes = np.bincount(labels.ravel())[1:]
    limit = max(min_pixels, int(sizes.max() * min_fraction))
    small = np.isin(labels, np.nonzero(sizes < limit)[0] + 1)
    rgba[small, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def _erode(mask: np.ndarray, size: int) -> np.ndarray:
    """Square erosion: True where the whole ``size`` x ``size`` window around the pixel is True."""
    if size <= 1:
        return mask.copy()
    pad = size // 2
    padded = np.pad(mask.astype(np.int32), pad, constant_values=0)
    total = padded.cumsum(0).cumsum(1)
    total = np.pad(total, ((1, 0), (1, 0)))
    h, w = mask.shape
    window = (total[size:size + h, size:size + w] - total[:h, size:size + w]
              - total[size:size + h, :w] + total[:h, :w])
    return window == size * size


def enclosed_background(rgba: np.ndarray, background: np.ndarray, tolerance: float = 20.0,
                        thickness: int = 9, min_core: int = 50) -> np.ndarray:
    """
    Mask of opaque regions that are really background: within a tight ``tolerance`` of its colour
    and thick (at least ``min_core`` pixels survive a ``thickness`` erosion). Thin light details (a
    blade's highlight, a white beard's strands) are left alone.
    """
    opaque = rgba[..., 3] > 0
    close = opaque & (np.sqrt(((rgba[..., :3].astype(np.float32) - background) ** 2).sum(-1)) <= tolerance)
    core = _erode(close, thickness)
    out = np.zeros_like(close)
    if core.sum() < min_core:
        return out
    # Only the regions with a thick core: flood from each core pixel through ``close``.
    h, w = close.shape
    for y, x in zip(*np.nonzero(core)):
        if out[y, x]:
            continue
        region = np.zeros_like(close)
        region[y, x] = True
        stack = [(y, x)]
        while stack:
            cy, cx = stack.pop()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and close[ny, nx] and not region[ny, nx]:
                    region[ny, nx] = True
                    stack.append((ny, nx))
        if (core & region).sum() >= min_core:
            out |= region
        else:
            core &= ~region  # don't flood this region again from its other core pixels
    return out


def trim_halo(rgba: np.ndarray, background: np.ndarray, tolerance: float, passes: int = 2) -> np.ndarray:
    """
    Full-resolution fringe removal: an opaque pixel next to a transparent one whose colour is within
    ``tolerance`` of the background becomes transparent, ``passes`` times (one ring each).
    """
    out = rgba.copy()
    distance = np.sqrt(((out[..., :3].astype(np.float32) - background) ** 2).sum(-1))
    near = distance <= tolerance
    for _ in range(passes):
        transparent = out[..., 3] == 0
        touches = np.zeros_like(transparent)
        for dy, dx in _NEIGHBOURS:
            touches |= _shift(transparent, dy, dx, True)
        ring = (out[..., 3] > 0) & touches & near
        if not ring.any():
            break
        out[ring, 3] = 0
    return out


def downscale_exact(image: Image.Image, size: Tuple[int, int], pixelate) -> Image.Image:
    """
    ``image`` as art pixels of exactly ``size``: resized (Lanczos) to a whole multiple of it, then
    ``pixelate``d by that block, so every art pixel comes from the same number of screen pixels.
    """
    width, height = max(1, size[0]), max(1, size[1])
    block = max(1, round(min(image.size[0] / width, image.size[1] / height)))
    rgba = image.convert("RGBA")
    if (rgba.size[0], rgba.size[1]) != (width * block, height * block):
        # Premultiplied, so the colour of transparent pixels (the old background) never bleeds in.
        rgba = rgba.convert("RGBa").resize((width * block, height * block), Image.Resampling.LANCZOS).convert("RGBA")
    return pixelate(rgba, block) if block > 1 else rgba
