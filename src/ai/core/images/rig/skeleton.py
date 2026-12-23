"""Joints: forward kinematics for legs (angles), two-bone IK for arms (hand targets), and the Pose."""

import math
from dataclasses import dataclass, field
from typing import Optional, Tuple

Point = Tuple[float, float]

THIGH, SHIN = 6, 7
UPPER_ARM, FOREARM = 5, 6
# The side of the shoulder-to-hand line the elbow goes to, for a character facing right (y down):
# a human elbow only bends one way, so it points back when the hand is low and forward-up when the
# hand is raised. The other side is a broken arm.
ELBOW_SIDE = 1


def fk(root: Point, angle: float, length: float) -> Point:
    """The end of a bone ``length`` long at ``angle`` degrees from straight down (positive = forward)."""
    a = math.radians(angle)
    return root[0] + math.sin(a) * length, root[1] + math.cos(a) * length


def ik(root: Point, target: Point, first: float, second: float, bend: int = 1) -> Tuple[Point, Point]:
    """
    Two bones from ``root`` reaching for ``target``: (joint, end). ``bend`` picks the side the joint
    goes to (1 or -1). A target out of reach is approached in a straight line.
    """
    dx, dy = target[0] - root[0], target[1] - root[1]
    distance = max(1.5, min(math.hypot(dx, dy), first + second - 0.01))
    base = math.atan2(dy, dx)
    cos_a = (first * first + distance * distance - second * second) / (2 * first * distance)
    a = base + bend * math.acos(max(-1.0, min(1.0, cos_a)))
    joint = (root[0] + math.cos(a) * first, root[1] + math.sin(a) * first)
    end = (root[0] + math.cos(base) * distance, root[1] + math.sin(base) * distance)
    return joint, end


@dataclass
class Hand:
    """
    A hand target relative to its shoulder. ``bend`` is kept for old action files and ignored:
    elbows always bend the human way (``ELBOW_SIDE``).
    """
    x: float
    y: float
    bend: int = 1


@dataclass
class Pose:
    """
    One frame. Legs are (thigh angle, knee bend) in degrees, the near leg first. Hands are targets
    relative to their shoulder: ``weapon_hand`` holds the weapon, ``other_hand`` the shield (or the
    bow's string). ``weapon_angle`` tilts the weapon (0 = pointing up, 90 = forward); ``string``
    pulls a bow's string to the other hand; ``arrow`` is ``"nocked"`` or the x of an arrow in
    flight. ``lift`` raises the body off the ground (jumps); ``lean`` moves it forward or back.
    """
    near_leg: Tuple[float, float] = (6.0, -4.0)
    far_leg: Tuple[float, float] = (-6.0, -4.0)
    weapon_hand: Hand = field(default_factory=lambda: Hand(1, 10, -1))
    other_hand: Hand = field(default_factory=lambda: Hand(-1, 10, 1))
    weapon_angle: float = 20.0
    string: bool = False
    arrow: Optional[object] = None
    other_arm_front: bool = False       # the other arm drawn in front of the body (drawing a bow)
    lean: float = 0.0
    lift: float = 0.0
    flutter: int = 0
    effect: Optional[str] = None        # "slash" | "spark" | "bolt" | "flash"
