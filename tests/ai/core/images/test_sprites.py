"""Sprite post-processing on synthetic "fake pixel art": no model involved."""

from optional_deps import require

require("PIL")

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


def figure(height: int, width: int = 60, canvas: int = 512, colour=RED) -> Image.Image:
    """A solid figure standing on the bottom area of a white canvas (like one generated frame)."""
    image = Image.new("RGB", (canvas, canvas), WHITE)
    left = (canvas - width) // 2
    image.paste(colour, (left, canvas - 40 - height, left + width, canvas - 40))
    return image


class TestTable:
    def test_assemble_scales_aligns_and_tags(self):
        actions = {"idle": [figure(400)] * 4, "crouch": [figure(300), figure(400), figure(200), figure(400)]}
        sheet, layout = sprites.assemble_table(actions, cell=128, height=100, colors=8)
        assert sheet.size == (512, 256) and layout.rows == 2 and layout.cols == 4
        assert layout.tags == [("idle", 0, 3, "forward"), ("crouch", 4, 7, "forward")]
        alpha = np.asarray(sheet)[..., 3] > 0
        idle = alpha[:128, :128]
        rows = np.where(idle.any(1))[0]
        assert rows.max() == 128 - 4 - 1 and abs((rows.max() - rows.min() + 1) - 100) <= 2  # standing = 100 px
        crouch = alpha[128:, 256:384]
        assert np.where(crouch.any(1))[0].max() == 128 - 4 - 1  # same ground line
        cols = np.where(idle.any(0))[0]
        assert abs((cols.min() + cols.max()) / 2 - 64) <= 2      # centred

    def test_jump_frames_are_lifted(self):
        actions = {"idle": [figure(400)], "jump": [figure(400)] * 4}
        sheet, _ = sprites.assemble_table(actions, cell=128, height=100, colors=8)
        bottoms = [np.where(np.asarray(sheet)[128:, c * 128:(c + 1) * 128, 3].any(1))[0].max() for c in range(4)]
        assert bottoms[0] == 128 - 4 - 1 and bottoms[2] < bottoms[1] < bottoms[0]  # take-off, rising, apex

    def test_a_frame_drawn_smaller_is_scaled_back(self):
        # The model drew the second idle frame at half size: it comes out near the others' size.
        actions = {"idle": [figure(400, width=80), figure(200, width=40), figure(400, width=80)]}
        sheet, _ = sprites.assemble_table(actions, cell=128, height=100, colors=8)
        heights = [len(np.where(np.asarray(sheet)[:, c * 128:(c + 1) * 128, 3].any(1))[0]) for c in range(3)]
        assert abs(heights[1] - 50 * sprites.SIZE_CORRECTION[1]) <= 2 and heights[0] == heights[2] == 100

    def test_tag_sequence(self):
        assert sprites.tag_sequence(0, 2, "pingpong") == [0, 1, 2, 1]
        assert sprites.tag_sequence(4, 7) == [4, 5, 6, 7]
        assert sprites.tag_sequence(4, 6, "reverse") == [6, 5, 4]

    def test_mirror_row(self):
        sheet = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        sheet.putpixel((0, 0), RED + (255,))
        out = sprites.mirror_row(sheet, sprites.SheetLayout(rows=2, cols=2), source=0, target=1)
        assert out.getpixel((31, 32))[3] == 255 and out.getpixel((0, 0))[3] == 255

    def test_too_wide_pose_is_shrunk_into_the_cell(self):
        actions = {"idle": [figure(400)], "attack": [figure(300, width=500)]}
        sheet, _ = sprites.assemble_table(actions, cell=128, height=100)
        assert np.asarray(sheet)[128:, :, 3].any()

    def test_empty_frames_raise(self):
        with pytest.raises(ValueError, match="No character"):
            sprites.assemble_table({"idle": [Image.new("RGB", (64, 64), WHITE)]})

    def test_mirror_rows(self):
        sheet = Image.new("RGBA", (64, 32), (0, 0, 0, 0))
        sheet.putpixel((1, 5), (255, 0, 0, 255))
        layout = sprites.SheetLayout(rows=1, cols=2, tags=[("run", 0, 1, "forward")])
        out, mirrored = sprites.mirror_rows(sheet, layout)
        assert out.size == (64, 64) and out.getpixel((30, 37))[3] == 255  # flipped inside its own cell
        assert mirrored.tags == [("run", 0, 1, "forward"), ("run_left", 2, 3, "forward")]

    def test_preview_gif(self, tmp_path):
        sheet = Image.new("RGBA", (64, 64), (255, 0, 0, 255))
        sheet.paste((0, 0, 255, 255), (32, 0, 64, 64))  # second column differs, so the GIF has 2 frames
        layout = sprites.SheetLayout(rows=2, cols=2, tags=[("a", 0, 1, "forward"), ("b", 2, 3, "forward")])
        path = tmp_path / "p.gif"
        sprites.preview_gif(sheet, layout, str(path), scale=2)
        gif = Image.open(path)
        assert gif.size == (128, 64) and gif.n_frames == 2

    def test_every_action_has_four_poses(self):
        assert all(len(poses) == 4 for poses in sprites.ACTIONS.values())
        assert all(len(set(poses)) == 4 for poses in sprites.ACTIONS.values())
        assert set(sprites.DEFAULT_TABLE_ACTIONS) <= set(sprites.ACTIONS)

    def test_table_base_model_routes_base_and_frames(self):
        import base64, io
        from ai.core.images.sprite_jobs import SpriteSpec, make_sprite

        buf = io.BytesIO()
        figure(400).save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        calls = []

        def fake_draw(body):
            calls.append(body)
            return {"model": body["model"], "data": [{"b64_json": b64, "seed": body["seed"]}]}

        spec = SpriteSpec(prompt="a knight", mode="table", actions=["walk", "jump"],
                          base_model="images/pixel-art-z", seed=42)
        make_sprite(spec, fake_draw)
        assert len(calls) == 9
        assert calls[0]["model"] == "images/pixel-art-z" and "raw_prompt" not in calls[0]
        assert all(c["model"] == "images/pixel-art" and c.get("raw_prompt") is True and c.get("ref_images") == [b64]
                   for c in calls[1:])
        assert len({c["seed"] for c in calls[1:5]}) == 1  # walk frames share one seed
        assert len({c["seed"] for c in calls[5:9]}) == 1  # jump frames share one seed
        assert calls[1]["seed"] != calls[5]["seed"]       # different actions use different seeds
