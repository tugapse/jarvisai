import json

import pytest

from ai.core.images import rig
from ai.core.images.rig.actions import ActionError, load_actions, parse_action, pose_from_dict

WAVE = {"description": "Waves hello", "frame_ms": 150, "frames": [
    {"weapon_hand": [6, -8, -1], "tilt": -20},
    {"weapon_hand": [8, -9, -1], "tilt": 10, "flutter": 1},
]}


def write(folder, name, data):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(data) if not isinstance(data, str) else data)


def test_system_actions_load_in_order():
    library = load_actions(user_folder=None)
    assert list(library) == ["idle", "walk", "run", "attack", "jump", "hurt"]
    assert rig.default_actions(library) == ["idle", "walk", "attack", "jump"]
    assert sorted(library["attack"].weapons) == ["bow", "staff", "sword"]


def test_user_files_add_and_replace(tmp_path):
    write(tmp_path, "wave", WAVE)
    write(tmp_path, "idle", {"description": "Mine", "frames": [{}]})
    library = load_actions(str(tmp_path))
    assert library["wave"].source == "user" and len(library["wave"].poses("bow")) == 2
    assert library["idle"].description == "Mine" and library["idle"].source == "user"
    sheet, tags, counts = rig.render_actions(rig.CharacterLook(weapon="sword"), ["idle", "wave"], library)
    assert counts == {"idle": 1, "wave": 2} and sheet.size == (2 * rig.CELL, 2 * rig.CELL)


def test_broken_user_files_are_skipped_and_reported(tmp_path):
    write(tmp_path, "bad", "{not json")
    write(tmp_path, "wrong", {"frames": [{"near_leg": [1]}]})
    library = load_actions(str(tmp_path))
    assert "bad" not in library and "wrong" not in library and "idle" in library
    assert len(load_actions.errors) == 2 and any("near_leg" in e for e in load_actions.errors)


def test_pose_values():
    pose = pose_from_dict({"tilt": 10, "weapon_hand": [1, 2]}, "sword")
    assert pose.weapon_angle == 40 and pose.weapon_hand.bend == 1
    assert pose_from_dict({"weapon_angle": 90}, "sword").weapon_angle == 90
    for bad in ({"effect": "boom"}, {"arrow": True}, {"jump": 1}):
        with pytest.raises(ActionError):
            pose_from_dict(bad)
    with pytest.raises(ActionError, match="unknown weapon"):
        parse_action({"weapons": {"axe": [{}]}}, "x")


def test_jobs_take_user_actions(tmp_path, monkeypatch):
    from ai.core.images.rig import actions
    from ai.core.images.sprite_jobs import rig_actions
    write(tmp_path, "wave", WAVE)
    monkeypatch.setattr(actions, "user_dir", lambda: str(tmp_path))
    assert rig_actions("idle,wave") == ["idle", "wave"]
    with pytest.raises(ValueError, match="wave"):
        rig_actions("dance")  # the message lists what there is


def test_user_folder_starts_with_a_readme_and_an_example(tmp_path, monkeypatch):
    from ai.core.images.rig import actions
    folder = tmp_path / "sprites" / "actions"
    monkeypatch.setattr(actions, "user_dir", lambda: str(folder))
    library = load_actions()
    assert (folder / "README.md").exists() and "wave" not in library  # the example isn't an action yet
    (folder / "wave.json.example").rename(folder / "wave.json")
    wave = load_actions()["wave"]
    assert wave.source == "user" and wave.description == "Waves hello"


def test_summary_counts_frames_per_weapon():
    summary = load_actions(user_folder=None)["attack"].summary()
    assert summary["frames"] == 4 and summary["weapon_frames"] == {"bow": 6, "staff": 5, "sword": 5}
