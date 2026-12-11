import json

import pytest

from ai.modules.localize import export as xp
from ai.modules.localize.engine import LocalizeEngine
from ai.modules.localize.profile import LocaleProfile

PROFILE = {"profile": "test", "source_lang": "en-EN", "languages": ["pt-PT"], "src": "src", "ext": ["py"],
           "catalog": {"dir": "locales"}}


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(tmp_path):
    _write(tmp_path / ".agents" / "locale.json", json.dumps(PROFILE))
    (tmp_path / "src").mkdir()
    locales = tmp_path / "locales"
    _write(locales / "en-EN" / "cli" / "memory.lang",
           "// a comment\n@[help.list]\nList the memories\n\n@[error.not_found]\nMemory {name} not found.\nCheck the name.\n")
    _write(locales / "en-EN" / "app.lang", "@[title]\nJarvis {{beta}}\n")
    _write(locales / "pt-PT" / "cli" / "memory.lang", "@[help.list]\nListar as memórias\n\n@[gone]\nSem origem\n")
    _write(locales / "fr-FR" / "app.lang", "@[title]\nJarvis {{bêta}}\n")
    return LocalizeEngine(LocaleProfile.load(str(tmp_path)))


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_one_flat_file_per_language(tmp_path):
    result = _project(tmp_path).export()
    out = tmp_path / ".agents" / "locale" / "export"
    assert result["files"] == [".agents/locale/export/en-EN.json", ".agents/locale/export/pt-PT.json",
                               ".agents/locale/export/fr-FR.json"]
    assert _read(out / "en-EN.json") == {"app.title": "Jarvis {{beta}}", "cli.memory.help.list": "List the memories",
                                         "cli.memory.error.not_found": "Memory {name} not found.\nCheck the name."}
    assert _read(out / "pt-PT.json") == {"cli.memory.help.list": "Listar as memórias"}
    assert result["languages"]["pt-PT"] == {"keys": 1, "missing": 2, "orphans": 1}
    assert result["languages"]["fr-FR"]["keys"] == 1


def test_fallback_fills_missing_keys_with_source_text(tmp_path):
    _project(tmp_path).export(languages=["pt-PT"], fallback=True)
    texts = _read(tmp_path / ".agents" / "locale" / "export" / "pt-PT.json")
    assert texts["cli.memory.help.list"] == "Listar as memórias"
    assert texts["app.title"] == "Jarvis {{beta}}"
    assert "cli.memory.gone" not in texts


def test_single_nested_file_at_a_given_path(tmp_path):
    result = _project(tmp_path).export(out="public/i18n.json", languages=["en-EN", "pt-PT"], single=True, nested=True)
    assert result["files"] == ["public/i18n.json"]
    data = _read(tmp_path / "public" / "i18n.json")
    assert list(data) == ["en-EN", "pt-PT"]
    assert data["en-EN"]["cli"]["memory"]["help"]["list"] == "List the memories"
    assert data["pt-PT"] == {"cli": {"memory": {"help": {"list": "Listar as memórias"}}}}


def test_unknown_language_is_refused(tmp_path):
    with pytest.raises(ValueError, match="de-DE"):
        _project(tmp_path).export(languages=["de-DE"])


def test_nest_refuses_a_key_that_starts_another_and_writes_nothing(tmp_path):
    with pytest.raises(ValueError, match="a.b"):
        xp.nest({"a.b": "x", "a.b.c": "y"})
    with pytest.raises(ValueError):
        xp.write({"en-EN": {"texts": {"a.b.c": "y", "a.b": "x"}}}, str(tmp_path / "out"), nested=True)
    assert not (tmp_path / "out").exists()
