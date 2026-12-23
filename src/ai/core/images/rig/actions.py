"""
Rig actions as data: one JSON file per action. The system's are in this package
(``rig/actions/*.json``); files in the user's ``sprites/actions/`` add actions or replace them by
name. A file:

    {
      "name": "wave",                      # optional: the file name otherwise
      "description": "Waves hello",
      "frame_ms": 140,                     # optional (default 120)
      "default": false,                    # one of the actions drawn when none is asked for
      "order": 100,                        # where it lists and where its row goes (system: 10-60)
      "frames": [ POSE, ... ],             # every weapon...
      "weapons": {"bow": [ POSE, ... ]}    # ...unless it has its own frames
    }

A POSE (every key optional):

    near_leg, far_leg   [thigh angle, knee bend] in degrees (0 = straight down, + = forward)
    weapon_hand         [x, y] relative to its shoulder (a third value, the old elbow side, is ignored:
                        elbows always bend the human way)
    other_hand          the same for the other hand (shield, bow string)
    tilt                the weapon's angle relative to how the weapon rests (sword, bow, staff)
    weapon_angle        or an absolute angle (0 = pointing up, 90 = forward)
    lean, lift          body forward/back, off the ground (pixels)
    string, arrow       bow: string pulled to the other hand; "nocked" or an arrow's x in flight
    other_arm_front     the other arm drawn in front of the body
    flutter             0 or 1: loose cloth and hair blown back
    effect              "slash", "spark", "bolt" or "flash"
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ai.core.images.rig.skeleton import Hand, Pose

SYSTEM_DIR = Path(__file__).parent / "actions"
EFFECTS = ("slash", "spark", "bolt", "flash")
REST_ANGLE = {"bow": 18.0, "sword": 30.0, "staff": 4.0, "none": 0.0}
MAX_FRAMES = 16


class ActionError(ValueError):
    """A rig action file that cannot be used (the message says why and where)."""


@dataclass
class Action:
    name: str
    description: str = ""
    frame_ms: int = 120
    default: bool = False
    order: int = 100
    frames: List[dict] = field(default_factory=list)
    weapons: Dict[str, List[dict]] = field(default_factory=dict)
    source: str = "system"          # system | user
    path: str = ""

    def poses(self, weapon: str) -> List[Pose]:
        return [pose_from_dict(p, weapon) for p in (self.weapons.get(weapon) or self.frames)]

    def summary(self) -> dict:
        return {"name": self.name, "description": self.description, "frames": len(self.frames),
                "weapons": sorted(self.weapons), "weapon_frames": self.weapon_frames(),
                "frame_ms": self.frame_ms, "default": self.default, "source": self.source}

    def weapon_frames(self) -> Dict[str, int]:
        """Frames per weapon that has its own (an archer's attack has more than a punch)."""
        return {weapon: len(poses) for weapon, poses in sorted(self.weapons.items())}


def _pair(value, what: str) -> tuple:
    if not (isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)):
        raise ActionError(f"{what} must be [number, number]")
    return float(value[0]), float(value[1])


def _hand(value, what: str) -> Hand:
    if not (isinstance(value, (list, tuple)) and len(value) in (2, 3)
            and all(isinstance(v, (int, float)) for v in value)):
        raise ActionError(f"{what} must be [x, y] or [x, y, elbow side]")
    bend = int(value[2]) if len(value) == 3 else 1
    return Hand(float(value[0]), float(value[1]), 1 if bend >= 0 else -1)


def pose_from_dict(data: dict, weapon: str = "none") -> Pose:
    """A Pose from a JSON pose (see the module docstring); ActionError when a value is wrong."""
    if not isinstance(data, dict):
        raise ActionError("a pose must be an object")
    unknown = set(data) - {"near_leg", "far_leg", "weapon_hand", "other_hand", "tilt", "weapon_angle", "lean",
                           "lift", "string", "arrow", "other_arm_front", "flutter", "effect"}
    if unknown:
        raise ActionError(f"unknown pose keys: {', '.join(sorted(unknown))}")
    pose = Pose()
    if "near_leg" in data:
        pose.near_leg = _pair(data["near_leg"], "near_leg")
    if "far_leg" in data:
        pose.far_leg = _pair(data["far_leg"], "far_leg")
    if "weapon_hand" in data:
        pose.weapon_hand = _hand(data["weapon_hand"], "weapon_hand")
    if "other_hand" in data:
        pose.other_hand = _hand(data["other_hand"], "other_hand")
    rest = REST_ANGLE.get(weapon, 0.0)
    if "weapon_angle" in data:
        pose.weapon_angle = float(data["weapon_angle"])
    else:
        pose.weapon_angle = rest + float(data.get("tilt", 0))
    for key in ("lean", "lift"):
        if key in data:
            setattr(pose, key, float(data[key]))
    pose.string = bool(data.get("string", False))
    pose.other_arm_front = bool(data.get("other_arm_front", False))
    pose.flutter = int(bool(data.get("flutter", 0)))
    arrow = data.get("arrow")
    if arrow is not None and arrow != "nocked" and (isinstance(arrow, bool) or not isinstance(arrow, (int, float))):
        raise ActionError('arrow must be "nocked" or a number')
    pose.arrow = arrow
    effect = data.get("effect")
    if effect is not None and effect not in EFFECTS:
        raise ActionError(f"effect must be one of {', '.join(EFFECTS)}")
    pose.effect = effect
    return pose


def parse_action(data: dict, name: str, source: str = "user", path: str = "") -> Action:
    """An Action from a file's JSON; every pose is checked. ActionError names the problem."""
    if not isinstance(data, dict):
        raise ActionError(f"{path or name}: the file must hold a JSON object")
    name = str(data.get("name") or name).strip().lower()
    if not name or not name.replace("_", "").replace("-", "").isalnum():
        raise ActionError(f"{path or name}: the name must be letters, digits, - or _")
    frames = data.get("frames") or []
    weapons = data.get("weapons") or {}
    if not isinstance(frames, list) or not isinstance(weapons, dict):
        raise ActionError(f"{path or name}: frames must be a list and weapons an object")
    if not frames and not weapons:
        raise ActionError(f"{path or name}: no frames")
    for weapon, poses in [("", frames)] + list(weapons.items()):
        if weapon and weapon not in REST_ANGLE:
            raise ActionError(f"{path or name}: unknown weapon {weapon!r} ({', '.join(REST_ANGLE)})")
        if not isinstance(poses, list) or len(poses) > MAX_FRAMES:
            raise ActionError(f"{path or name}: at most {MAX_FRAMES} frames per action")
        for index, pose in enumerate(poses):
            try:
                pose_from_dict(pose, weapon or "none")
            except ActionError as e:
                raise ActionError(f"{path or name}: {weapon + ' ' if weapon else ''}frame {index}: {e}") from None
    if not frames:  # an action only for some weapons: the others use the first set
        frames = next(iter(weapons.values()))
    frame_ms = data.get("frame_ms", 120)
    if not isinstance(frame_ms, (int, float)) or not 20 <= frame_ms <= 2000:
        raise ActionError(f"{path or name}: frame_ms must be 20 to 2000")
    return Action(name=name, description=str(data.get("description") or ""), frame_ms=int(frame_ms),
                  default=bool(data.get("default", False)), order=int(data.get("order", 100)), frames=frames, weapons=weapons, source=source, path=path)


def user_dir() -> Optional[str]:
    """``<user>/sprites/actions`` (None when the user directory can't be found)."""
    try:
        from ai.services.directory_manager import DirectoryManager
        return os.path.join(DirectoryManager().get_user_directory(), "sprites", "actions")
    except Exception:
        return None


EXAMPLE = {
    "_comment": "An example: rename this file to wave.json to use it. Keys starting with _ are ignored.",
    "name": "wave",
    "description": "Waves hello",
    "frame_ms": 150,
    "default": False,
    "order": 70,
    "frames": [
        {"weapon_hand": [6, -8, -1], "tilt": -20},
        {"weapon_hand": [8, -10, -1], "tilt": 10, "flutter": 1},
        {"weapon_hand": [6, -8, -1], "tilt": -20},
        {"weapon_hand": [8, -10, -1], "tilt": 10},
    ],
}

README = """Your own skeleton animation actions, one JSON file per action.

- A new name adds an action; the name of a built-in one (idle, walk, run, attack, jump, hurt)
  replaces it. Copy a built-in file to start: `ai sprite --list-actions` lists them.
- Files are read on every job: no restart. A broken file is skipped and --list-actions says why.
- wave.json.example is an example: rename it to wave.json to try it.
- The format: the "Your own actions" section of the Images guide (guide/11-images.md).
"""


def ensure_user_dir(folder: Optional[str] = None) -> Optional[str]:
    """Create the user's actions folder with a README and an example the first time; its path."""
    folder = folder or user_dir()
    if not folder or os.path.isdir(folder):
        return folder
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "README.md"), "w", encoding="utf-8") as f:
            f.write(README)
        with open(os.path.join(folder, "wave.json.example"), "w", encoding="utf-8") as f:
            f.write(json.dumps(EXAMPLE, indent=2) + "\n")
    except OSError:
        pass  # a read-only home: the folder is only a place for the user's files
    return folder


def _read_dir(folder, source: str, out: Dict[str, Action], errors: List[str]) -> None:
    if not folder or not os.path.isdir(folder):
        return
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                action = parse_action(json.load(f), name[:-5], source, path)
        except (OSError, ValueError) as e:  # json.JSONDecodeError and ActionError are ValueErrors
            errors.append(f"{path}: {e}" if not str(e).startswith(path) else str(e))
            continue
        out[action.name] = action


def load_actions(user_folder: Optional[str] = "auto") -> Dict[str, Action]:
    """
    Every action by name: the system's, then the user's (same name = replaced). A broken user file
    is skipped; ``load_errors`` lists why.
    """
    actions: Dict[str, Action] = {}
    errors: List[str] = []
    _read_dir(SYSTEM_DIR, "system", actions, errors)
    _read_dir(ensure_user_dir() if user_folder == "auto" else user_folder, "user", actions, errors)
    load_actions.errors = errors
    return dict(sorted(actions.items(), key=lambda item: (item[1].order, item[0])))


load_actions.errors = []


def default_actions(actions: Dict[str, Action]) -> List[str]:
    return [name for name, action in actions.items() if action.default] or list(actions)[:4]
