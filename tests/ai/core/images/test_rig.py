import base64
import io

import numpy as np
import pytest
from PIL import Image

from ai.core.images import rig
from ai.core.images.rig.render import GROUND
from ai.core.images.sprite_jobs import SpriteSpec, make_sprite, rig_actions


def character_png(size=512) -> bytes:
    """A standing figure in bands on white: red hat, skin head, blue body, green legs, brown feet."""
    image = Image.new("RGB", (size, size), (255, 255, 255))
    x0, x1 = size // 2 - 40, size // 2 + 40
    bands = [(60, 90, (180, 40, 40)), (90, 150, (236, 182, 140)), (150, 300, (50, 80, 180)),
             (300, 430, (60, 130, 60)), (430, 460, (100, 60, 30))]
    for top, bottom, colour in bands:
        image.paste(colour, (x0, top, x1, bottom))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def rows_of(image):
    return np.nonzero((np.asarray(image)[..., 3] > 0).any(1))[0]


class TestLook:
    def test_parts_from_description(self):
        elf = rig.look_from_description("an elf archer with a longbow and a red bandana")
        assert (elf.weapon, elf.headwear, elf.ears, elf.outfit) == ("bow", "bandana", "pointed", "tunic")
        assert elf.headwear_colour == rig.look.COLOURS["red"]
        wizard = rig.look_from_description("an old wizard with a long blue robe, a white beard and a staff")
        assert (wizard.weapon, wizard.headwear, wizard.outfit, wizard.beard) == ("staff", "hat", "robe", True)
        assert wizard.outfit_colour == rig.look.COLOURS["blue"] == wizard.headwear_colour  # the hat matches
        knight = rig.look_from_description("a knight with a sword and a round shield")
        assert (knight.weapon, knight.shield, knight.headwear, knight.outfit) == ("sword", True, "helmet", "armor")
        assert rig.look_from_description("a cat").weapon == "none"
        dwarf = rig.look_from_description("a dwarf with a long red beard and a steel helmet")
        assert dwarf.long_beard and dwarf.beard_colour == rig.look.COLOURS["red"]
        assert dwarf.headwear_colour == rig.look.COLOURS["steel"]

    def test_named_slots(self):
        assert rig.named_slots("a wizard in a blue robe") >= {"outfit_colour"}
        assert rig.named_slots("a wizard") == set()

    def test_colours_from_a_drawing(self):
        from ai.core.images import sprites
        cut = sprites.cut_out(Image.open(io.BytesIO(character_png())).convert("RGB"))
        look = rig.sample_colours(rig.look_from_description("a wizard with a hat"), cut)
        assert look.outfit_colour[2] > 150 and look.headwear_colour[0] > 150  # blue robe, red hat
        kept = rig.sample_colours(rig.look_from_description("a wizard in a green robe"), cut, keep={"outfit_colour"})
        assert kept.outfit_colour == rig.look.COLOURS["green"]


class TestRender:
    @pytest.mark.parametrize("weapon", ["none", "sword", "bow", "staff"])
    def test_every_action_renders(self, weapon):
        look = rig.CharacterLook(weapon=weapon, shield=weapon == "sword")
        sheet, tags, counts = rig.render_actions(look, rig.ACTIONS)
        assert [t[0] for t in tags] == list(rig.ACTIONS)
        assert sheet.size == (rig.CELL * max(counts.values()), rig.CELL * len(rig.ACTIONS))
        for name, start, end, _d in tags:
            for index in range(start, end + 1):
                r, c = divmod(index, sheet.size[0] // rig.CELL)
                cell = sheet.crop((c * rig.CELL, r * rig.CELL, (c + 1) * rig.CELL, (r + 1) * rig.CELL))
                assert cell.getchannel("A").getbbox(), (name, index)

    def test_feet_on_the_ground_and_jumps_lifted(self):
        look = rig.CharacterLook()
        idle = rig.render_pose(look, rig.poses.poses("idle", "none")[0])
        assert rows_of(idle).max() in (GROUND, GROUND + 1)
        apex = rig.render_pose(look, rig.poses.poses("jump", "none")[2])
        assert rows_of(apex).max() < GROUND - 6

    def test_the_bow_attack_draws_the_string(self):
        look = rig.CharacterLook(weapon="bow")
        rest, full = (rig.render_pose(look, p) for p in (rig.poses.poses("attack", "bow")[0], rig.poses.poses("attack", "bow")[3]))
        string = np.array([232, 226, 210])
        count = lambda image: int((np.abs(np.asarray(image)[..., :3].astype(int) - string).sum(-1) == 0).sum())
        assert count(full) > count(rest)  # a V of string to the drawing hand


class TestRigMode:
    def test_one_drawing_then_the_rig(self):
        calls = []

        def draw(body):
            calls.append(body)
            return {"model": "images/pixel-art", "data": [{"b64_json": base64.b64encode(character_png()).decode(), "seed": 3}]}

        result = make_sprite(SpriteSpec(prompt="an elf archer", mode="rig", actions=["walk", "attack"]), draw)
        assert len(calls) == 1 and calls[0]["model"] == "images/pixel-art" and calls[0]["width"] == 768
        assert result.layout.rows == 2 and result.layout.cols == 6 and result.look["weapon"] == "bow"
        files = result.files("elf")
        assert {"elf.png", "elf.json", "elf.gif", "elf-look.json", "elf-raw/base.png"} <= set(files)
        assert result.summary()["parts"]["ears"] == "pointed"

    def test_a_reference_needs_no_drawing(self):
        ref = base64.b64encode(character_png()).decode()
        result = make_sprite(SpriteSpec(prompt="a knight with a shield", mode="rig", ref_b64=ref, mirror=True),
                             lambda body: pytest.fail("no drawing expected"))
        assert result.layout.rows == 2 * len(rig.DEFAULT_ACTIONS) and result.base_png is None

    def test_actions(self):
        assert rig_actions("") == list(rig.DEFAULT_ACTIONS)
        with pytest.raises(ValueError):
            rig_actions("idle,dance")


def test_chat_command_and_cli_take_the_rig():
    from types import SimpleNamespace

    from ai.agents.chat_ui.image_commands import parse_sprite
    from ai.cli.sprite import DEFAULTS, sprite_spec
    assert parse_sprite("rig walk,attack mirror an elf") == {
        "mode": "rig", "actions": "walk,attack", "mirror": True, "description": "an elf"}
    args = SimpleNamespace(**{**DEFAULTS, "sprite_prompt": "an elf", "sprite_rig": True, "sprite_actions": "walk"})
    assert sprite_spec(args, None).mode == "rig"


def test_cli_lists_the_actions(capsys):
    import ai.functions as func
    from ai.cli.sprite import _list_actions
    from ai.color import Color
    lines = []
    _list_actions(lines.append, Color)
    assert any(" attack " in line and "bow 6" in line for line in lines) and any("sprites/actions" in line for line in lines)


def test_colours_skip_straps_held_items_and_headwear_shadows():
    image = Image.new("RGB", (400, 500), (255, 255, 255))
    paint = lambda box, colour: image.paste(colour, box)
    paint((160, 40, 240, 70), (210, 30, 30))      # bandana
    paint((160, 70, 190, 110), (70, 45, 30))      # hair at the back of the head
    paint((190, 70, 240, 110), (236, 182, 140))   # face
    paint((160, 70, 175, 80), (115, 18, 20))      # the bandana's shadow on the hair
    paint((150, 120, 250, 280), (85, 120, 55))    # green tunic
    paint((180, 120, 220, 260), (110, 60, 30))    # brown vest at the chest
    paint((170, 120, 178, 280), (40, 22, 14))     # a dark strap
    paint((260, 60, 330, 300), (150, 96, 52))     # a bow held in front, outside the legs
    paint((165, 280, 235, 420), (60, 70, 50))     # legs
    paint((165, 420, 235, 450), (90, 55, 30))     # boots
    from ai.core.images import sprites
    look = rig.sample_colours(rig.look_from_description("an archer with a red bandana"), sprites.cut_out(image))
    assert look.outfit_colour[1] > look.outfit_colour[0]            # green, not the strap or the bow
    assert look.vest[0] > look.vest[2] and look.vest[0] >= 90        # the brown vest
    assert abs(look.hair[0] - 70) < 30 and look.hair[1] > 25         # the hair, not the red shadow


def test_elbows_bend_the_human_way():
    from ai.core.images.rig.parts import arm
    from ai.core.images.rig.canvas import Frame
    from ai.core.images.rig import skeleton
    shoulder = (30.0, 20.0)
    for bend in (1, -1):  # an old file's elbow side changes nothing
        elbow, _ = skeleton.ik(shoulder, (33.0, 28.0), skeleton.UPPER_ARM, skeleton.FOREARM, skeleton.ELBOW_SIDE)
        assert elbow[0] < shoulder[0] + 1  # a low hand in front: the elbow points back
        hand = arm(Frame(64), rig.CharacterLook(), shoulder, (33.0, 28.0), bend, far=False, draw=False)
        assert hand == arm(Frame(64), rig.CharacterLook(), shoulder, (33.0, 28.0), -bend, far=False, draw=False)
    raised, _ = skeleton.ik(shoulder, (34.0, 10.0), skeleton.UPPER_ARM, skeleton.FOREARM, skeleton.ELBOW_SIDE)
    assert raised[0] > shoulder[0]  # a raised hand: the elbow points forward
