"""A pose -> one frame; actions -> a sheet with its layout."""

from typing import Dict, List, Sequence, Tuple

import numpy as np
from PIL import Image

from ai.core.images.rig import parts
from ai.core.images.rig.canvas import Frame
from ai.core.images.rig.look import CharacterLook
from ai.core.images.rig.poses import poses
from ai.core.images.rig.skeleton import Pose

CELL = 64
GROUND = 60          # the row under the feet
CENTRE = CELL // 2


def _origin(pose: Pose) -> Tuple[float, float]:
    """The body origin that puts the lowest foot on the ground (then lifted for a jump)."""
    lowest = max(parts.ankle_of((0, 31), *pose.near_leg)[1], parts.ankle_of((0, 31), *pose.far_leg)[1])
    return CENTRE + pose.lean, GROUND - 1 - lowest - pose.lift


def render_pose(look: CharacterLook, pose: Pose) -> Image.Image:
    frame = Frame(CELL)
    ox, oy = o = _origin(pose)
    near_shoulder, far_shoulder = (ox + 1, oy + 19), (ox - 1, oy + 19)
    near_hip, far_hip = (ox + 1, oy + 31), (ox - 1, oy + 31)
    weapon_far = look.shield  # a shield goes on the near arm, the weapon behind
    w_shoulder = far_shoulder if weapon_far else near_shoulder
    o_shoulder = near_shoulder if weapon_far else far_shoulder
    w_target = (w_shoulder[0] + pose.weapon_hand.x, w_shoulder[1] + pose.weapon_hand.y)
    o_target = (o_shoulder[0] + pose.other_hand.x, o_shoulder[1] + pose.other_hand.y)
    w_hand = parts.arm(frame, look, w_shoulder, w_target, pose.weapon_hand.bend, far=weapon_far, draw=False)
    o_hand = parts.arm(frame, look, o_shoulder, o_target, pose.other_hand.bend, far=not weapon_far, draw=False)

    def weapon_and_arm(far: bool) -> None:
        if look.weapon == "sword":
            parts.sword(frame, look, w_hand, pose.weapon_angle)
        elif look.weapon == "staff":
            parts.staff(frame, look, w_hand, pose.weapon_angle, glow=pose.effect in ("spark", "bolt"))
        elif look.weapon == "bow":
            parts.bow(frame, look, w_hand, pose.weapon_angle, o_hand if pose.string else None)
            if pose.arrow == "nocked":
                parts.arrow(frame, o_hand, (w_hand[0] + 4, o_hand[1]))
        parts.arm(frame, look, w_shoulder, w_target, pose.weapon_hand.bend, far=far)
        if look.weapon != "none":
            parts.hand(frame, look, w_hand, far=far)

    # Back to front.
    if weapon_far:
        weapon_and_arm(far=True)
    elif not pose.other_arm_front:
        parts.arm(frame, look, o_shoulder, o_target, pose.other_hand.bend, far=True)
    parts.leg(frame, look, far_hip, *pose.far_leg, far=True)
    parts.behind_head(frame, look, o, pose.flutter)
    if look.outfit == "robe":
        parts.leg(frame, look, near_hip, *pose.near_leg, far=False)
        parts.torso(frame, look, o)
    else:
        parts.torso(frame, look, o)
        parts.leg(frame, look, near_hip, *pose.near_leg, far=False)
    parts.head(frame, look, o, pose.flutter)
    if weapon_far:
        parts.arm(frame, look, o_shoulder, o_target, pose.other_hand.bend, far=False)
        parts.shield(frame, look, o_hand)
    else:
        weapon_and_arm(far=False)
        if pose.other_arm_front:
            parts.arm(frame, look, o_shoulder, o_target, pose.other_hand.bend, far=False)
    if pose.effect == "slash":
        parts.slash(frame, w_shoulder, -20, 130)
    elif pose.effect == "spark" and look.weapon == "staff":
        parts.spark(frame, _staff_top(w_hand, pose.weapon_angle))
    elif pose.effect == "bolt":
        top = _staff_top(w_hand, pose.weapon_angle)
        parts.spark(frame, (min(CELL - 4, top[0] + 12), top[1]), size=2)
    if pose.effect == "flash":  # hit: the whole body flashes light red
        pixels = frame.pixels
        body = pixels[..., 3] > 0
        pixels[body, :3] = (pixels[body, :3] * 0.45 + np.array([255, 120, 110]) * 0.55).astype(np.uint8)
    if isinstance(pose.arrow, (int, float)) and not isinstance(pose.arrow, bool):
        y = o_hand[1]
        parts.arrow(frame, (pose.arrow + CENTRE - 24, y), (pose.arrow + CENTRE - 16, y))
    return frame.image()


def _staff_top(grip, angle):
    import math
    a = math.radians(angle)
    return grip[0] + math.sin(a) * parts.STAFF_TOP, grip[1] - math.cos(a) * parts.STAFF_TOP


def render_actions(look: CharacterLook, actions: Sequence[str], library=None) -> Tuple[Image.Image, list, Dict[str, int]]:
    """
    Every action's frames: (sheet, tags as (name, from, to, direction), frames per action).
    ``library`` maps names to Actions (default: the system's and the user's action files).
    """
    from ai.core.images.rig.poses import available
    library = library if library is not None else available()
    rows: Dict[str, List[Image.Image]] = {a: [render_pose(look, p) for p in poses(a, look.weapon, library)]
                                          for a in actions}
    cols = max(len(frames) for frames in rows.values())
    sheet = Image.new("RGBA", (CELL * cols, CELL * len(rows)), (0, 0, 0, 0))
    tags = []
    for r, (name, frames) in enumerate(rows.items()):
        for c, image in enumerate(frames):
            sheet.alpha_composite(image, (c * CELL, r * CELL))
        tags.append((name, r * cols, r * cols + len(frames) - 1, "forward"))
    return sheet, tags, {name: len(frames) for name, frames in rows.items()}
