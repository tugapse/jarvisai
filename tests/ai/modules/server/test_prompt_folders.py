"""Listing prompts by folder: the client's chat uses only the 'chat' folder."""

import pytest

from ai.modules.server.services.prompt_manager import (
    InvalidPathError, PromptConflictError, PromptManager, PromptNotFoundError,
)


@pytest.fixture
def manager(tmp_path):
    (tmp_path / "chat" / "work").mkdir(parents=True)
    (tmp_path / "chat" / "brief.md").write_text("Be brief.")
    (tmp_path / "chat" / "work" / "review.md").write_text("Review.")
    (tmp_path / "agent.md").write_text("Agent.")
    return PromptManager(tmp_path)


def test_chat_folder_lists_only_its_prompts_with_full_paths(manager):
    assert sorted(p["path"] for p in manager.list_prompts("chat")) == ["chat/brief", "chat/work/review"]


def test_missing_folder_is_empty(manager):
    assert manager.list_prompts("nope") == []


@pytest.mark.parametrize("folder", ["../", "chat/../..", "/etc"])
def test_folder_outside_the_root_is_refused(manager, folder):
    with pytest.raises(InvalidPathError):
        manager.list_prompts(folder)


@pytest.fixture
def overlay(tmp_path):
    system, user = tmp_path / "system", tmp_path / "user"
    (system / "chat").mkdir(parents=True)
    (system / "chat" / "brief.md").write_text("Be brief.")
    (system / "chat" / "long.md").write_text("Be long.")
    (system / "backup" / "chat").mkdir(parents=True)
    (system / "backup" / "chat" / "old.md").write_text("Old.")
    (user / "chat").mkdir(parents=True)
    (user / "chat" / "mine.md").write_text("Mine.")
    return PromptManager(system, user_dir=user), system, user


def test_overlay_lists_both_folders_user_first(overlay):
    manager, _, _ = overlay
    manager.save_prompt("chat/brief", "Shorter.")
    listed = {p["path"]: p for p in manager.list_prompts()}
    assert set(listed) == {"chat/brief", "chat/long", "chat/mine"}  # backup/ is not listed
    assert (listed["chat/brief"]["source"], listed["chat/brief"]["has_default"]) == ("user", True)
    assert (listed["chat/long"]["source"], listed["chat/long"]["has_default"]) == ("system", False)
    assert (listed["chat/mine"]["source"], listed["chat/mine"]["has_default"]) == ("user", False)


def test_saving_a_system_prompt_writes_a_user_copy(overlay):
    manager, system, user = overlay
    manager.update_prompt("chat/brief", "Shorter.")
    assert (system / "chat" / "brief.md").read_text() == "Be brief."
    assert (user / "chat" / "brief.md").read_text() == "Shorter."
    assert manager.read_prompt("chat/brief") == "Shorter."


def test_deleting_a_user_copy_reverts_to_the_default(overlay):
    manager, system, _ = overlay
    manager.save_prompt("chat/brief", "Shorter.")
    assert manager.delete_prompt("chat/brief") == {"reverted": True}
    assert manager.read_prompt("chat/brief") == "Be brief."
    assert manager.delete_prompt("chat/mine") == {"reverted": False}
    with pytest.raises(PromptNotFoundError):
        manager.read_prompt("chat/mine")


def test_a_builtin_prompt_cant_be_deleted(overlay):
    manager, system, _ = overlay
    with pytest.raises(PromptConflictError):
        manager.delete_prompt("chat/long")
    assert (system / "chat" / "long.md").is_file()


@pytest.mark.parametrize("path", ["../x", "chat/../../x"])
def test_overlay_paths_cant_escape(overlay, path):
    manager, _, _ = overlay
    with pytest.raises(InvalidPathError):
        manager.save_prompt(path, "x")
