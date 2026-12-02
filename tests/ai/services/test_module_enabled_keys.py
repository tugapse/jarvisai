"""Every module's <NAME>_ENABLED key is written to config.json (missing ones with their default)."""

import json

import pytest

from ai.config import ProgramConfig, ProgramSetting
from ai.services.module_registry import ModuleRegistry


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({
        "MODEL_CONFIG_NAME": "default.json", "VOICE_ENABLED": False, "TOOLS_WEB_ENABLED": False,
    }), encoding="utf-8")
    return tmp_path


def registry(root, overrides=None):
    data = json.loads((root / "config.json").read_text())
    data.update(overrides or {})
    data[str(ProgramSetting.ROOT_DIRECTORY)] = str(root)
    reg = ModuleRegistry(ProgramConfig(data))
    reg._manifest = {name: (lambda: None) for name in reg._manifest}  # check only, load nothing
    return reg


def saved(root):
    return json.loads((root / "config.json").read_text())


def test_missing_keys_are_added_with_their_default(root):
    reg = registry(root)
    reg.load_all()
    data = saved(root)
    for name in ModuleRegistry.TOOL_MODULES:
        key = f"{name.upper()}_ENABLED"
        assert key in data
    assert data["TOOLS_FILESYSTEM_ENABLED"] is True and data["KNOWLEDGE_ENABLED"] is True
    assert data["VECTOR_MEMORY_ENABLED"] is ("vector_memory" in reg._enabled_by_default)


def test_existing_keys_keep_their_value(root):
    registry(root).load_all()
    data = saved(root)
    assert data["VOICE_ENABLED"] is False and data["TOOLS_WEB_ENABLED"] is False


def test_in_memory_overrides_are_not_written(root):
    # e.g. -md or --modules: they change this run, never config.json
    registry(root, {"MODEL_CONFIG_NAME": "other.json", "KNOWLEDGE_ENABLED": False}).load_all()
    data = saved(root)
    assert data["MODEL_CONFIG_NAME"] == "default.json" and "KNOWLEDGE_ENABLED" not in data


def test_nothing_written_when_all_keys_exist(root):
    registry(root).load_all()
    before = (root / "config.json").stat().st_mtime_ns
    registry(root).load_all()
    assert (root / "config.json").stat().st_mtime_ns == before


def test_no_config_file_is_fine(tmp_path):
    reg = ModuleRegistry(ProgramConfig({str(ProgramSetting.ROOT_DIRECTORY): str(tmp_path)}))
    reg._manifest = {name: (lambda: None) for name in reg._manifest}
    reg.load_all()
    assert not (tmp_path / "config.json").exists()
