import base64
import json

import pytest

from ai.core.images.rig import ActionError, load_actions
from ai.core.images.rig import actions as actions_module
from ai.core.images.rig.editor import (
    action_to_dict, delete_user_action, format_action, preview_frames, save_user_action,
)

WAVE = {"description": "Waves", "frame_ms": 150, "frames": [{"weapon_hand": [6, -8, -1]}, {"tilt": 10}]}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module, "user_dir", lambda: str(tmp_path))
    return tmp_path


def test_save_load_and_delete(folder):
    save_user_action("wave", WAVE)
    text = (folder / "wave.json").read_text()
    assert json.loads(text)["frames"][1] == {"tilt": 10} and '\n    {"tilt": 10}\n' in text
    data = action_to_dict(load_actions()["wave"])
    assert data["source"] == "user" and not data["overrides_system"] and data["frame_ms"] == 150
    assert delete_user_action("wave") and "wave" not in load_actions()
    assert not delete_user_action("wave") and not delete_user_action("../x")


def test_saving_a_builtin_name_overrides_it_and_delete_restores(folder):
    builtin = action_to_dict(load_actions(user_folder=None)["idle"])
    save_user_action("idle", {**builtin, "frame_ms": 300})
    idle = action_to_dict(load_actions()["idle"])
    assert idle["overrides_system"] and idle["frame_ms"] == 300
    delete_user_action("idle")
    assert load_actions()["idle"].source == "system"


def test_bad_drafts_are_refused(folder):
    with pytest.raises(ActionError):
        save_user_action("wave", {"frames": [{"near_leg": "x"}]})
    with pytest.raises(ActionError):
        save_user_action("../evil", WAVE)
    assert list(folder.glob("*.json")) == []


def test_preview_renders_each_frame():
    result = preview_frames(WAVE, "sword")
    assert len(result["frames"]) == 2 and result["frame_ms"] == 150 and not result["own_frames"]
    assert base64.b64decode(result["frames"][0]).startswith(b"\x89PNG")
    attack = action_to_dict(load_actions(user_folder=None)["attack"])
    bow = preview_frames(attack, "bow", {"skin": [200, 150, 120], "hair": [10, 10, 10]})
    assert len(bow["frames"]) == 6 and bow["own_frames"]


def test_format_keeps_order():
    text = format_action({"frames": [{}], "name": "x", "weapons": {}})
    assert text.index('"name"') < text.index('"frames"') and '"weapons"' not in text
