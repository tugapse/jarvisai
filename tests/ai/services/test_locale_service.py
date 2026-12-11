import json

import pytest

import ai.services.locale_service as locale_module
from ai.services.locale_service import LocaleService
from ai.services.system_locale import detect_system_locale, normalize_tag


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def locales(tmp_path):
    root = tmp_path / "locales"
    _write(root / "en-EN" / "meta.lang", "@[label]\nEnglish\n")
    _write(root / "pt-PT" / "meta.lang", "@[label]\nPortuguês\n")
    _write(root / "en-EN" / "cli" / "x.lang",
           "@[help.ok]\nAgent {agent} undefined.\n\n"
           "@[help.pos]\nItem {0} of {1}\n\n"
           "@[help.bad]\nBroken {agent\n\n"
           "@[help.only_en]\nOnly in English\n\n"
           "@[help.block]\nUsage:\n  ai x list      list them\n\n  ai x show ID   show one\n")
    _write(root / "pt-PT" / "cli" / "x.lang", "@[help.ok]\nAgente {agent} não definido.\n")
    return root


@pytest.fixture
def service(locales):
    s = LocaleService(locales_dir=locales)
    s.load()
    return s


@pytest.fixture
def no_system_locale(monkeypatch):
    monkeypatch.setattr(locale_module, "detect_system_locale", lambda environ=None: None)


# --------------------------------------------------------------------------- normalize / detect

@pytest.mark.parametrize("raw, tag", [
    ("pt_PT.UTF-8", "pt-PT"),
    ("pt-pt", "pt-PT"),
    ("en_US@euro", "en-US"),
    ("en_GB.ISO-8859-1@euro", "en-GB"),
    ("zh-Hans-CN", "zh-CN"),
    ("es-419", "es-419"),
    ("pt", "pt"),
    ("C", None),
    ("POSIX", None),
    ("C.UTF-8", None),
    ("Portuguese_Portugal", None),
    ("", None),
    (None, None),
])
def test_normalize_tag(raw, tag):
    assert normalize_tag(raw) == tag


def _detect(environ, platform="linux", windows=None):
    return detect_system_locale(environ, platform=platform, windows_reader=lambda: windows)


def test_detect_reads_posix_variables_in_gettext_order(monkeypatch):
    monkeypatch.setattr("ai.services.system_locale._from_python_locale", lambda: None)
    assert _detect({"LANG": "pt_PT.UTF-8"}) == "pt-PT"
    assert _detect({"LANG": "pt_PT.UTF-8", "LC_MESSAGES": "en_GB.UTF-8"}) == "en-GB"
    assert _detect({"LANG": "pt_PT.UTF-8", "LC_ALL": "fr_FR.UTF-8", "LC_MESSAGES": "en_GB"}) == "fr-FR"
    assert _detect({"LANG": "pt_PT.UTF-8", "LANGUAGE": "es_ES:en"}) == "es-ES"
    assert _detect({"LANG": "C.UTF-8", "LANGUAGE": "es_ES"}) is None  # gettext ignores LANGUAGE under C
    assert _detect({}) is None


def test_detect_on_windows_uses_the_display_language(monkeypatch):
    monkeypatch.setattr("ai.services.system_locale._from_python_locale", lambda: None)
    assert _detect({}, platform="win32", windows="pt-PT") == "pt-PT"
    assert _detect({"LANG": "en_US.UTF-8"}, platform="win32", windows="pt-PT") == "en-US"  # Git Bash
    assert _detect({}, platform="linux", windows="pt-PT") is None


def test_detect_falls_back_to_python_locale(monkeypatch):
    monkeypatch.setattr("ai.services.system_locale._from_python_locale", lambda: "de-DE")
    assert _detect({}, platform="win32", windows=None) == "de-DE"


# --------------------------------------------------------------------------- choosing the locale

def test_match_locale(service):
    assert service.match_locale("pt_PT.UTF-8") == "pt-PT"
    assert service.match_locale("en-US") == "en-EN"
    assert service.match_locale("pt_BR") == "pt-PT"
    assert service.match_locale("fr_FR") is None
    assert service.match_locale(None) is None


def test_preferred_locale_order(service, tmp_path, monkeypatch):
    root = tmp_path / "ai-root"
    _write(root / "config.json", json.dumps({"LOCALE": "pt-PT"}))
    monkeypatch.setattr(locale_module, "detect_system_locale", lambda environ=None: "en-US")
    env = {"AI_ASSISTANT_DIRECTORY": str(root)}

    assert service.preferred_locale(env) == ("pt-PT", "LOCALE")
    assert service.preferred_locale({**env, "JARVIS_LOCALE": "en_GB"}) == ("en-EN", "JARVIS_LOCALE")

    _write(root / "config.json", json.dumps({}))
    assert service.preferred_locale(env) == ("en-EN", "system")


def test_preferred_locale_skips_unknown_choices(service, tmp_path, monkeypatch):
    root = tmp_path / "ai-root"
    _write(root / "config.json", json.dumps({"LOCALE": "fr-FR"}))
    monkeypatch.setattr(locale_module, "detect_system_locale", lambda environ=None: "pt_PT.UTF-8")
    env = {"AI_ASSISTANT_DIRECTORY": str(root), "JARVIS_LOCALE": "de-DE"}
    assert service.preferred_locale(env) == ("pt-PT", "system")


def test_preferred_locale_defaults_to_english(service, tmp_path, no_system_locale):
    env = {"AI_ASSISTANT_DIRECTORY": str(tmp_path / "missing")}
    assert service.preferred_locale(env) == ("en-EN", "default")


def test_broken_config_json_is_ignored(service, tmp_path, no_system_locale):
    root = tmp_path / "ai-root"
    _write(root / "config.json", "{ not json")
    assert service.preferred_locale({"AI_ASSISTANT_DIRECTORY": str(root)}) == ("en-EN", "default")


def test_get_instance_starts_in_the_preferred_locale(locales, monkeypatch):
    monkeypatch.setenv("JARVIS_LOCALE", "pt-PT")
    LocaleService.reset_instance()
    try:
        instance = LocaleService.get_instance(locales_dir=locales)
        assert instance.current_locale == "pt-PT"
        assert instance.get("cli.x.help.ok", agent="X") == "Agente X não definido."
    finally:
        LocaleService.reset_instance()


def test_set_locale_accepts_system_style_names(service):
    service.set_locale("pt_PT.UTF-8")
    assert service.current_locale == "pt-PT"
    service.set_locale("xx-XX")
    assert service.current_locale == "pt-PT"


# --------------------------------------------------------------------------- lookups

def test_default_locale_is_en_EN(service):
    assert service.default_locale == "en-EN"


def test_missing_key_falls_back_to_english(service):
    service.set_locale("pt-PT")
    assert service.get("cli.x.help.only_en") == "Only in English"
    assert service.get("cli.x.nope") == "cli.x.nope"


def test_named_placeholders(service):
    assert service.get("cli.x.help.ok", agent="X") == "Agent X undefined."


def test_bad_format_never_raises(service):
    assert service.get("cli.x.help.pos", n=1) == "Item {0} of {1}"      # IndexError
    assert service.get("cli.x.help.bad", agent="X") == "Broken {agent"   # ValueError
    assert service.get("cli.x.help.ok", other="X") == "Agent {agent} undefined."  # KeyError


def test_multiline_values_keep_indentation_and_paragraphs(service):
    assert service.get("cli.x.help.block") == "Usage:\n  ai x list      list them\n\n  ai x show ID   show one"


def test_placeholders_named_like_parameters(tmp_path):
    lang = tmp_path / "en-EN"
    lang.mkdir()
    (lang / "x.lang").write_text("@[msg]\nModel {key} in {locale}\n", encoding="utf-8")
    service = LocaleService(str(tmp_path))
    service.load()
    assert service.get("x.msg", key="a", locale="b") == "Model a in b"
