"""Sprite post-processing on synthetic "fake pixel art": no model involved."""

import numpy as np
import pytest
from PIL import Image

from ai.core.images import sprites

RED, BLUE, WHITE, BLACK = (200, 30, 30), (30, 60, 200), (250, 250, 250), (10, 10, 10)


def fake_pixel_art(art: np.ndarray, block: int, noise: float = 12.0, seed: int = 0) -> Image.Image:
    """Each art pixel becomes a noisy block x block square, like diffusion output."""
    rng = np.random.default_rng(seed)
    big = np.kron(art, np.ones((block, block, 1))).astype(np.float32)
    big += rng.normal(0, noise, big.shape)
    return Image.fromarray(np.clip(big, 0, 255).astype(np.uint8), "RGB")


def character(size: int = 32) -> np.ndarray:
    """A white background with a red body, black outline and a white eye enclosed in it."""
    art = np.full((size, size, 3), WHITE, dtype=np.float32)
    art[8:28, 10:22] = BLACK
    art[9:27, 11:21] = RED
    art[12:14, 14:16] = WHITE  # enclosed: must stay opaque
    art[20:27, 11:21] = BLUE
    return art


class TestPixelate:
    def test_recovers_the_art_grid(self):
        art = character()
        small = sprites.pixelate(fake_pixel_art(art, 4), 4)
        assert small.size == (32, 32)
        got = np.asarray(small)[..., :3].astype(int)
        error = np.abs(got - art.astype(int))
        assert error.max() < 32 and np.median(error) < 8  # each pixel is its block colour (noise sigma 12), not a blur

    def test_sharp_edge_inside_a_block_picks_the_majority(self):
        block = np.zeros((4, 4, 3), dtype=np.uint8)
        block[:, :3] = RED  # 12 red, 4 black
        assert np.asarray(sprites.pixelate(Image.fromarray(block), 4))[0, 0, :3].tolist() == list(RED)

    def test_block_one_is_a_copy(self):
        image = Image.new("RGB", (8, 8), RED)
        assert sprites.pixelate(image, 1).size == (8, 8)


class TestBackground:
    def test_border_background_is_transparent_but_enclosed_white_stays(self):
        small = sprites.pixelate(fake_pixel_art(character(), 4), 4)
        alpha = np.asarray(sprites.remove_background(small))[..., 3]
        assert alpha[0, 0] == 0 and alpha[31, 31] == 0       # background
        assert alpha[15, 15] == 255                           # body
        assert alpha[12, 14] == 255                           # the white eye inside the outline

    def test_tolerance(self):
        image = Image.new("RGB", (4, 4), (250, 250, 250))
        image.putpixel((0, 0), (200, 200, 200))  # 86 away from the background
        assert np.asarray(sprites.remove_background(image, tolerance=48))[0, 0, 3] == 255
        assert np.asarray(sprites.remove_background(image, tolerance=100))[0, 0, 3] == 0


def test_reduce_palette_keeps_alpha():
    rng = np.random.default_rng(1)
    rgba = np.dstack([rng.integers(0, 255, (16, 16, 3)), np.full((16, 16), 255)]).astype(np.uint8)
    rgba[0, 0, 3] = 0
    out = sprites.reduce_palette(Image.fromarray(rgba, "RGBA"), 8)
    assert sprites.count_colors(out) <= 8 and np.asarray(out)[0, 0, 3] == 0
    assert sprites.count_colors(sprites.reduce_palette(Image.fromarray(rgba, "RGBA"), 0)) > 8


def test_make_sheet_walk_layout():
    art = np.full((128, 128, 3), WHITE, dtype=np.float32)
    for r in range(4):
        for c in range(4):
            art[r * 32 + 8:r * 32 + 24, c * 32 + 10:c * 32 + 22] = RED if (r + c) % 2 else BLUE
    sheet = sprites.make_sheet(fake_pixel_art(art, 4), sprites.WALK4, block=4, colors=8)
    alpha = np.asarray(sheet)[..., 3]
    assert sheet.size == (128, 128) and sheet.mode == "RGBA"
    assert alpha[0, 0] == 0 and alpha[16, 16] == 255 and alpha[16 + 96, 16 + 96] == 255
    assert sprites.count_colors(sheet) <= 8


def test_aseprite_json():
    data = sprites.aseprite_json("knight.png", (128, 128), sprites.WALK4, duration_ms=120)
    frames = data["frames"]
    assert len(frames) == 16 and frames["walk_down 0"]["frame"] == {"x": 0, "y": 0, "w": 32, "h": 32}
    assert frames["walk_left 1"]["frame"]["y"] == 32 and frames["lying 0"]["frame"] == {"x": 96, "y": 96, "w": 32, "h": 32}
    assert {"name": "walk_up", "from": 12, "to": 14, "direction": "pingpong"} in data["meta"]["frameTags"]
    assert data["meta"]["image"] == "knight.png" and frames["arms_up 0"]["duration"] == 120


def test_upscale():
    assert sprites.upscale(Image.new("RGBA", (32, 16)), 4).size == (128, 64)
