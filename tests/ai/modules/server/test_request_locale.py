"""F5: each request is answered in the language its Accept-Language asks for."""

from optional_deps import require

require("fastapi")

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from ai.modules.server.middleware import RequestLocaleMiddleware, request_language
from ai.services.locale_service import LocaleService, language_headers, request_locale, use_locale

KEY = "modules.server.routers.knowledge.error.knowledge_module_disabled"
EN = "Knowledge module disabled (KNOWLEDGE_ENABLED)."
PT = "Módulo de conhecimento desativado (KNOWLEDGE_ENABLED)."


def text():
    return LocaleService.get_instance().get(KEY)


def client():
    app = FastAPI()

    @app.get("/async-error")
    async def async_error():
        raise HTTPException(status_code=503, detail=text())

    @app.get("/sync-error")
    def sync_error():                         # runs in the thread pool
        raise HTTPException(status_code=503, detail=text())

    @app.get("/stream")
    def stream():
        return StreamingResponse(iter([text(), "|", language_headers()["Accept-Language"]]))

    app.add_middleware(RequestLocaleMiddleware)
    return TestClient(app)


def server_language(monkeypatch, locale):
    monkeypatch.setattr(LocaleService.get_instance(), "current_locale", locale)


def test_errors_follow_the_request_language(monkeypatch):
    server_language(monkeypatch, "en-EN")
    api = client()
    for path in ("/async-error", "/sync-error"):
        assert api.get(path, headers={"Accept-Language": "pt-PT"}).json()["detail"] == PT
        assert api.get(path, headers={"Accept-Language": "pt-BR,en;q=0.5"}).json()["detail"] == PT


def test_streamed_texts_and_relay_headers_follow_it(monkeypatch):
    server_language(monkeypatch, "en-EN")
    assert client().get("/stream", headers={"Accept-Language": "pt-PT"}).text == f"{PT}|pt-PT"


def test_server_language_without_a_usable_header(monkeypatch):
    server_language(monkeypatch, "pt-PT")
    api = client()
    assert api.get("/async-error").json()["detail"] == PT
    assert api.get("/async-error", headers={"Accept-Language": "xx-YY, *"}).json()["detail"] == PT
    assert api.get("/stream").text == f"{PT}|pt-PT"     # a relay sends on the server's own language
    assert api.get("/async-error", headers={"Accept-Language": "en-US"}).json()["detail"] == EN


def test_request_language_picks_the_first_tag_with_catalogs():
    assert request_language("fr-FR, pt;q=0.9, en;q=0.8") == "pt-PT"
    assert request_language("fr-FR") is None
    assert request_language("") is None


def test_use_locale_is_scoped(monkeypatch):
    server_language(monkeypatch, "en-EN")
    with use_locale("pt-PT"):
        assert request_locale() == "pt-PT" and text() == PT
        assert language_headers() == {"Accept-Language": "pt-PT"}
    assert request_locale() is None and text() == EN
    assert language_headers() == {"Accept-Language": "en-EN"}
