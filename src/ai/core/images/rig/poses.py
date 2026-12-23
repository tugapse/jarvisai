"""
The poses of every action. Attacks depend on the weapon: a bow is drawn and loosed, a sword
swung, a staff casts, bare hands punch.
"""

from typing import Dict, List

from ai.core.images.rig.skeleton import Hand, Pose

ACTIONS = ("idle", "walk", "run", "attack", "jump", "hurt")
DEFAULT_ACTIONS = ("idle", "walk", "attack", "jump")


def _rest_angle(weapon: str) -> float:
    return {"bow": 18.0, "sword": 30.0, "staff": 4.0}.get(weapon, 0.0)


def idle(weapon: str) -> List[Pose]:
    out = []
    for knee in (0, 6, 12, 6):
        out.append(Pose(near_leg=(6, -knee), far_leg=(-6, -knee), weapon_angle=_rest_angle(weapon),
                        weapon_hand=Hand(2, 10 - knee // 4, -1), other_hand=Hand(-1, 10 - knee // 4, 1)))
    return out


def walk(weapon: str) -> List[Pose]:
    thigh = [30, 14, -6, -28, -16, 16]
    bend = [-4, -18, -8, -6, -62, -44]
    out = []
    for i in range(6):
        j = (i + 3) % 6
        swing = [3, 1, -1, -3, -1, 1][i]
        out.append(Pose(near_leg=(thigh[i], bend[i]), far_leg=(thigh[j], bend[j]),
                        weapon_hand=Hand(2 - swing, 9, -1), other_hand=Hand(-1 + swing, 9, 1),
                        weapon_angle=_rest_angle(weapon) + swing * 2, flutter=i % 2))
    return out


def run(weapon: str) -> List[Pose]:
    thigh = [42, 20, -8, -40, -20, 26]
    bend = [-10, -40, -20, -10, -90, -70]
    out = []
    for i in range(6):
        j = (i + 3) % 6
        swing = [5, 2, -2, -5, -2, 2][i]
        out.append(Pose(near_leg=(thigh[i], bend[i]), far_leg=(thigh[j], bend[j]),
                        weapon_hand=Hand(4 - swing, 7, -1), other_hand=Hand(-1 + swing, 7, 1),
                        weapon_angle=_rest_angle(weapon) + 30, lean=2, lift=[0, 1, 2, 0, 1, 2][i], flutter=i % 2))
    return out


def jump(weapon: str) -> List[Pose]:
    rest = _rest_angle(weapon)
    return [
        Pose(near_leg=(30, -60), far_leg=(20, -60), weapon_hand=Hand(4, 8, -1), other_hand=Hand(-3, 8, 1),
             weapon_angle=rest + 20, lean=1),
        Pose(near_leg=(10, -10), far_leg=(-10, -6), weapon_hand=Hand(4, 3, -1), other_hand=Hand(-4, -5, 1),
             weapon_angle=rest + 20, lift=6, flutter=1),
        Pose(near_leg=(50, -90), far_leg=(30, -90), weapon_hand=Hand(5, 2, -1), other_hand=Hand(-4, 2, 1),
             weapon_angle=rest + 30, lift=10),
        Pose(near_leg=(24, -50), far_leg=(-10, -40), weapon_hand=Hand(5, 6, -1), other_hand=Hand(-5, 5, 1),
             weapon_angle=rest + 20, lift=0, flutter=1),
    ]


def hurt(weapon: str) -> List[Pose]:
    rest = _rest_angle(weapon)
    return [
        Pose(near_leg=(-14, -20), far_leg=(-26, -10), weapon_hand=Hand(-4, 2, -1), other_hand=Hand(-7, -2, 1),
             weapon_angle=rest - 40, lean=-4, lift=1, flutter=1, effect="flash"),
        Pose(near_leg=(-16, -30), far_leg=(-28, -16), weapon_hand=Hand(-5, 3, -1), other_hand=Hand(-8, 0, 1),
             weapon_angle=rest - 50, lean=-5),
        Pose(near_leg=(4, -10), far_leg=(-10, -8), weapon_hand=Hand(0, 9, -1), other_hand=Hand(-2, 9, 1),
             weapon_angle=rest - 10, lean=-1),
    ]


STANCE = dict(near_leg=(18, -6), far_leg=(-16, -2))


def attack(weapon: str) -> List[Pose]:
    if weapon == "bow":
        return [
            Pose(**STANCE, weapon_hand=Hand(3, 9, -1), other_hand=Hand(-1, 9, 1), weapon_angle=20),
            Pose(**STANCE, weapon_hand=Hand(5, 8, -1), other_hand=Hand(-5, -7, 1), weapon_angle=12),
            Pose(**STANCE, weapon_hand=Hand(10, 1, -1), other_hand=Hand(7, 0, 1), weapon_angle=0,
                 arrow="nocked", other_arm_front=True),
            Pose(**STANCE, weapon_hand=Hand(11, -1, -1), other_hand=Hand(3, -2, -1), weapon_angle=0,
                 string=True, arrow="nocked", other_arm_front=True, lean=-1),
            Pose(**STANCE, weapon_hand=Hand(11, -1, -1), other_hand=Hand(-5, -1, -1), weapon_angle=0,
                 arrow=39, other_arm_front=True, lean=-1, flutter=1),
            Pose(**STANCE, weapon_hand=Hand(6, 6, -1), other_hand=Hand(-2, 8, 1), weapon_angle=14),
        ]
    if weapon == "sword":
        return [
            Pose(**STANCE, weapon_hand=Hand(-3, -6, 1), other_hand=Hand(4, 6, -1), weapon_angle=-60, lean=-1),
            Pose(**STANCE, weapon_hand=Hand(2, -9, -1), other_hand=Hand(4, 6, -1), weapon_angle=-10),
            Pose(near_leg=(30, -10), far_leg=(-24, -4), weapon_hand=Hand(9, 0, -1), other_hand=Hand(3, 7, -1),
                 weapon_angle=100, lean=2, effect="slash", flutter=1),
            Pose(near_leg=(30, -10), far_leg=(-24, -4), weapon_hand=Hand(7, 7, -1), other_hand=Hand(2, 8, -1),
                 weapon_angle=150, lean=2),
            Pose(**STANCE, weapon_hand=Hand(3, 8, -1), other_hand=Hand(1, 8, -1), weapon_angle=40),
        ]
    if weapon == "staff":
        return [
            Pose(**STANCE, weapon_hand=Hand(3, 8, -1), other_hand=Hand(-1, 9, 1), weapon_angle=4),
            Pose(**STANCE, weapon_hand=Hand(1, -2, -1), other_hand=Hand(-3, 2, 1), weapon_angle=-20, lean=-1),
            Pose(near_leg=(26, -8), far_leg=(-20, -4), weapon_hand=Hand(9, -3, -1), other_hand=Hand(6, 3, -1),
                 weapon_angle=60, lean=1, effect="spark", flutter=1),
            Pose(near_leg=(26, -8), far_leg=(-20, -4), weapon_hand=Hand(9, -2, -1), other_hand=Hand(5, 4, -1),
                 weapon_angle=60, lean=1, effect="bolt"),
            Pose(**STANCE, weapon_hand=Hand(3, 8, -1), other_hand=Hand(-1, 9, 1), weapon_angle=8),
        ]
    return [  # bare hands: a punch
        Pose(**STANCE, weapon_hand=Hand(3, 6, -1), other_hand=Hand(4, 4, -1)),
        Pose(**STANCE, weapon_hand=Hand(-1, 5, -1), other_hand=Hand(5, 3, -1), lean=-1),
        Pose(near_leg=(28, -8), far_leg=(-22, -4), weapon_hand=Hand(11, 0, -1), other_hand=Hand(2, 5, -1), lean=2),
        Pose(**STANCE, weapon_hand=Hand(4, 6, -1), other_hand=Hand(3, 5, -1)),
    ]


POSES = {"idle": idle, "walk": walk, "run": run, "attack": attack, "jump": jump, "hurt": hurt}


def poses(action: str, weapon: str) -> List[Pose]:
    return POSES[action](weapon)


def durations() -> Dict[str, int]:
    """Milliseconds per frame of each action."""
    return {"idle": 220, "walk": 120, "run": 90, "attack": 110, "jump": 140, "hurt": 140}
