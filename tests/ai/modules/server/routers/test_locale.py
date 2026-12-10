"""/api/v1/locale: the web UI's catalogs, in the language the browser asks for."""

from optional_deps import require

require("fastapi")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.config import ProgramSetting
from ai.modules.server.routers.locale import accepted_languages, router, web_locales
from ai.modules.server.services.frontend import web_locales_dir
from ai.services.locale_service import LocaleService


def catalogs(tmp_path):
    root = tmp_path / "locales"
    for lang, label, texts in (
        ("en-EN", "English", {"empty_state": "@[try]\nTry\n@[recent]\nRecent chats"}),
        ("pt-PT", "Português", {"empty_state": "@[try]\nExperimenta"}),
    ):
        (root / lang / "chat").mkdir(parents=True)
        (root / lang / "meta.lang").write_text(f"@[label]\n{label}", encoding="utf-8")
        for name, body in texts.items():
            (root / lang / "chat" / f"{name}.lang").write_text(body, encoding="utf-8")
    return root


def client(service):
    app = FastAPI()
    app.include_router(router)
    app.state.web_locales = service
    return TestClient(app)


def test_asked_language_with_english_for_missing_keys(tmp_path):
    body = client(web_locales(catalogs(tmp_path))).get("/api/v1/locale?lang=pt-PT").json()
    assert body["locale"] == "pt-PT" and body["default_locale"] == "en-EN"
    assert body["translations"]["chat.empty_state.try"] == "Experimenta"
    assert body["translations"]["chat.empty_state.recent"] == "Recent chats"
    assert {"key": "pt-PT", "label": "Português"} in body["available_locales"]


def test_browser_language_when_none_is_asked(tmp_path):
    api = client(web_locales(catalogs(tmp_path)))
    body = api.get("/api/v1/locale", headers={"Accept-Language": "fr-FR,pt;q=0.8,en;q=0.5"}).json()
    assert body["locale"] == "pt-PT"
    assert api.get("/api/v1/locale?lang=en-US").json()["locale"] == "en-EN"


def test_server_language_last(tmp_path, monkeypatch):
    monkeypatch.setattr(LocaleService.get_instance(), "current_locale", "pt-PT")
    body = client(web_locales(catalogs(tmp_path))).get("/api/v1/locale", headers={"Accept-Language": "de"}).json()
    assert body["locale"] == "pt-PT"


def test_no_catalogs_means_no_translations(tmp_path):
    assert web_locales(tmp_path / "missing") is None
    body = client(None).get("/api/v1/locale?lang=pt-PT").json()
    assert body == {"locale": "en-EN", "default_locale": "en-EN", "available_locales": [], "translations": {}}


def test_accepted_languages_by_weight():
    assert accepted_languages("en;q=0.5, pt-PT, *, de;q=0, pt;q=0.9") == ["pt-PT", "pt", "en"]
    assert accepted_languages(None) == []


def test_catalog_folder(tmp_path):
    assert web_locales_dir({}, tmp_path) == tmp_path / "locales"
    assert web_locales_dir({}, None) is None
    config = {ProgramSetting.SERVER_WEB_LOCALES_DIR: str(tmp_path / "dev")}
    assert web_locales_dir(config, tmp_path) == tmp_path / "dev"
