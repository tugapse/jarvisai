"""
Editing rig actions (the Studio's action editor): read an action as data, save the user's own
file, remove it, and render a draft's frames for a live preview. Nothing here touches the
built-in files: saving a built-in action's name writes a user file that replaces it, and removing
that file brings the built-in one back.
"""

import base64
import io
import json
import os
from dataclasses import fields
from typing import Dict, List, Optional

from ai.core.images.rig.actions import (
    Action, ActionError, MAX_FRAMES, REST_ANGLE, ensure_user_dir, load_actions, parse_action,
)
from ai.core.images.rig.look import CharacterLook
from ai.core.images.rig.render import render_pose

KEYS = ("name", "description", "frame_ms", "default", "order", "frames", "weapons")


def action_to_dict(action: Action) -> dict:
    """An action as its file holds it, plus where it comes from and whether a built-in one is under it."""
    system = load_actions(user_folder=None)
    return {"name": action.name, "description": action.description, "frame_ms": action.frame_ms,
            "default": action.default, "order": action.order, "frames": action.frames,
            "weapons": action.weapons, "source": action.source,
            "overrides_system": action.source == "user" and action.name in system}


def format_action(data: dict) -> str:
    """The file's text: the fields first, then one pose per line (easy to read and to diff)."""
    def poses(lst, indent):
        pad = " " * (indent + 2)
        return "[\n" + ",\n".join(pad + json.dumps(p) for p in lst) + "\n" + " " * indent + "]"
    items = []
    for key in KEYS:
        if key not in data or (key == "weapons" and not data[key]):
            continue
        value = data[key]
        if key == "frames":
            items.append(f'  "frames": {poses(value, 2)}')
        elif key == "weapons":
            inner = ",\n".join(f"    {json.dumps(w)}: {poses(p, 4)}" for w, p in value.items())
            items.append('  "weapons": {\n' + inner + "\n  }")
        else:
            items.append(f"  {json.dumps(key)}: {json.dumps(value)}")
    return "{\n" + ",\n".join(items) + "\n}\n"


def save_user_action(name: str, data: dict, folder: Optional[str] = None) -> Action:
    """Check a draft and write it as the user's ``<name>.json``; ActionError says what is wrong."""
    data = {**{k: v for k, v in (data or {}).items() if k in KEYS}, "name": name}
    action = parse_action(data, name, "user")
    folder = ensure_user_dir(folder)
    if not folder:
        raise ActionError("no folder for user actions")
    clean = {"name": action.name, "description": action.description, "frame_ms": action.frame_ms,
             "default": action.default, "order": action.order, "frames": data.get("frames") or action.frames,
             "weapons": action.weapons}
    path = os.path.join(folder, f"{action.name}.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(format_action(clean))
    os.replace(tmp, path)
    action.path = path
    return action


def delete_user_action(name: str, folder: Optional[str] = None) -> bool:
    """Remove the user's file for an action (a built-in one of that name comes back). False if none."""
    folder = folder or ensure_user_dir()
    if not folder or not name.replace("_", "").replace("-", "").isalnum():
        return False
    path = os.path.join(folder, f"{name.lower()}.json")
    if not os.path.isfile(path):
        return False
    os.remove(path)
    return True


def look_from_dict(data: Optional[dict], weapon: str) -> CharacterLook:
    """A look from a sprite's ``-look.json`` (unknown keys ignored), with the weapon being edited."""
    look = CharacterLook()
    for f in fields(CharacterLook):
        if data and f.name in data:
            value = data[f.name]
            setattr(look, f.name, tuple(value) if isinstance(value, list) else value)
    look.weapon = weapon
    if weapon != "sword" and not data:
        look.shield = False
    return look


def preview_frames(data: dict, weapon: str = "none", look: Optional[dict] = None) -> Dict[str, object]:
    """
    Render a draft action for one weapon: ``{"frames": [PNG base64, ...], "frame_ms", "own_frames"}``
    (``own_frames``: the weapon has its own frames). ActionError when the draft is wrong.
    """
    if weapon not in REST_ANGLE:
        raise ActionError(f"unknown weapon {weapon!r} ({', '.join(REST_ANGLE)})")
    draft = {k: v for k, v in (data or {}).items() if k in KEYS}
    action = parse_action({**draft, "name": draft.get("name") or "draft"}, "draft", "user")
    character = look_from_dict(look, weapon)
    images: List[str] = []
    for pose in action.poses(weapon)[:MAX_FRAMES]:
        buffer = io.BytesIO()
        render_pose(character, pose).save(buffer, "PNG")
        images.append(base64.b64encode(buffer.getvalue()).decode("ascii"))
    return {"frames": images, "frame_ms": action.frame_ms, "own_frames": weapon in action.weapons}
