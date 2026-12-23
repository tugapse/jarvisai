"""Pixel layers for the rig: each body part is drawn on its own layer, then outlined and shaded."""

import math
from typing import Tuple

import numpy as np
from PIL import Image

RGB = Tuple[int, int, int]
Point = Tuple[float, float]

OUTLINE: RGB = (34, 22, 20)


def darker(colour: RGB, factor: float = 0.72) -> RGB:
    return tuple(max(0, min(255, int(v * factor))) for v in colour)


class Layer:
    """One part: its colours and which pixels it covers."""

    def __init__(self, size: int):
        self.size = size
        self.rgb = np.zeros((size, size, 3), np.uint8)
        self.mask = np.zeros((size, size), bool)

    def px(self, x: float, y: float, colour: RGB) -> None:
        x, y = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
        if 0 <= x < self.size and 0 <= y < self.size:
            self.rgb[y, x] = colour
            self.mask[y, x] = True

    def stamp(self, x: float, y: float, width: int, colour: RGB) -> None:
        """A ``width`` x ``width`` square centred on (x, y)."""
        first = -(width // 2)
        for dy in range(first, first + width):
            for dx in range(first, first + width):
                self.px(x + dx, y + dy, colour)

    def line(self, a: Point, b: Point, width: int, colour: RGB) -> None:
        steps = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, width, colour)

    def thin(self, a: Point, b: Point, colour: RGB) -> None:
        """A one-pixel line."""
        steps = max(1, int(round(max(abs(b[0] - a[0]), abs(b[1] - a[1])))))
        for i in range(steps + 1):
            t = i / steps
            self.px(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, colour)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, colour: RGB) -> None:
        ys, xs = np.mgrid[0:self.size, 0:self.size]
        inside = ((xs + 0.5 - cx) / rx) ** 2 + ((ys + 0.5 - cy) / ry) ** 2 <= 1
        self.rgb[inside] = colour
        self.mask |= inside

    def polygon(self, points, colour: RGB) -> None:
        """A filled polygon (even-odd rule, pixel centres)."""
        ys, xs = np.mgrid[0:self.size, 0:self.size]
        px, py = xs + 0.5, ys + 0.5
        inside = np.zeros((self.size, self.size), bool)
        n = len(points)
        for i in range(n):
            (x1, y1), (x2, y2) = points[i], points[(i + 1) % n]
            if y1 == y2:
                continue
            crosses = ((y1 <= py) & (py < y2)) | ((y2 <= py) & (py < y1))
            x_at = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            inside ^= crosses & (px < x_at)
        self.rgb[inside] = colour
        self.mask |= inside


class Frame:
    """The frame being built: layers composited back to front, each with an outline ring."""

    def __init__(self, size: int):
        self.size = size
        self.pixels = np.zeros((size, size, 4), np.uint8)

    def layer(self) -> Layer:
        return Layer(self.size)

    def add(self, layer: Layer, outline: bool = True, shade: bool = True) -> None:
        mask = layer.mask
        if not mask.any():
            return
        rgb = layer.rgb.copy()
        if shade:  # light from the top right: the left and bottom edges are darker
            left = np.zeros_like(mask)
            left[:, 1:] = mask[:, :-1]
            below = np.zeros_like(mask)
            below[:-1] = mask[1:]
            edge = mask & (~left | ~below)
            rgb[edge] = (rgb[edge] * 0.8).astype(np.uint8)
        if outline:
            grown = mask.copy()
            grown[1:] |= mask[:-1]
            grown[:-1] |= mask[1:]
            grown[:, 1:] |= mask[:, :-1]
            grown[:, :-1] |= mask[:, 1:]
            ring = grown & ~mask
            self.pixels[ring, :3] = OUTLINE
            self.pixels[ring, 3] = 255
        self.pixels[mask, :3] = rgb[mask]
        self.pixels[mask, 3] = 255

    def image(self) -> Image.Image:
        return Image.fromarray(self.pixels, "RGBA")
