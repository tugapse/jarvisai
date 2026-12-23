import numpy as np
from PIL import Image

from ai.core.images import sprite_cleanup, sprites


def solid(size=(9, 9), colour=(120, 40, 40, 255)) -> np.ndarray:
    return np.full((size[1], size[0], 4), colour, dtype=np.uint8)


def test_despeckle_replaces_a_close_lone_pixel():
    pixels = solid()
    pixels[4, 4] = (135, 50, 45, 255)   # a slightly different shade, alone
    out = np.asarray(sprite_cleanup.despeckle(Image.fromarray(pixels, "RGBA")))
    assert tuple(out[4, 4]) == (120, 40, 40, 255)


def test_despeckle_keeps_a_contrasting_detail_and_transparency():
    pixels = solid()
    pixels[4, 4] = (250, 250, 250, 255)  # an eye highlight
    pixels[0, 0, 3] = 0
    out = np.asarray(sprite_cleanup.despeckle(Image.fromarray(pixels, "RGBA")))
    assert tuple(out[4, 4]) == (250, 250, 250, 255) and out[0, 0, 3] == 0


def test_drop_specks_removes_small_islands():
    pixels = np.zeros((40, 40, 4), dtype=np.uint8)
    pixels[5:35, 5:25] = (200, 0, 0, 255)  # the character
    pixels[2, 37] = (200, 0, 0, 255)       # dust
    out = np.asarray(sprite_cleanup.drop_specks(Image.fromarray(pixels, "RGBA")))
    assert out[2, 37, 3] == 0 and out[20, 15, 3] == 255


def test_trim_halo_removes_the_light_fringe_only():
    pixels = np.zeros((20, 20, 4), dtype=np.uint8)
    pixels[4:16, 4:16] = (235, 235, 235, 255)   # fringe ring, near the white background
    pixels[5:15, 5:15] = (40, 40, 160, 255)      # the body
    out = sprite_cleanup.trim_halo(pixels, np.array([255.0, 255.0, 255.0]), 60.0)
    assert out[4, 4, 3] == 0 and out[10, 10, 3] == 255 and out[5, 5, 3] == 255


def test_downscale_exact_size():
    image = Image.new("RGBA", (301, 517), (10, 20, 30, 255))
    out = sprite_cleanup.downscale_exact(image, (37, 64), sprites.pixelate)
    assert out.size == (37, 64) and out.getpixel((10, 10)) == (10, 20, 30, 255)


def test_enclosed_background_takes_thick_pockets_only():
    pixels = np.zeros((60, 60, 4), dtype=np.uint8)
    pixels[5:55, 5:55] = (120, 70, 40, 255)        # the character
    pixels[15:40, 15:40] = (252, 252, 250, 255)    # background shut in (inside a bow)
    pixels[10:45, 47:49] = (250, 250, 250, 255)    # a blade's thin highlight
    mask = sprite_cleanup.enclosed_background(pixels, np.array([255.0, 255.0, 255.0]))
    assert mask[20, 20] and not mask[20, 47] and not mask[8, 8]
