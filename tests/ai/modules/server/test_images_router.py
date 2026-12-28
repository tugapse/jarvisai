"""POST /api/v1/images/generations and GET /api/v1/images/models, with a fake hub."""

from optional_deps import require

require("fastapi")

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.modules.images.image_config import ImageConfigError
from ai.modules.images.sd_cpp_engine import ImageEngineError
from ai.modules.server.exceptions import ModelBusyError, ModelNotFoundError
from ai.modules.server.routers import images as images_router


class FakeHub:
    def __init__(self, relay_url=None, error=None):
        self.relay_url = relay_url
        self.error = error
        self.calls = []

    def generate_image(self, model, request, on_busy, client):
        self.calls.append((model, request, on_busy, client))
        if self.error:
            raise self.error
        return {"model": "images/z-image-turbo", "images": [{"png_b64": "AAAA", "seed": 42}],
                "width": 1024, "height": 1024, "steps": 8, "load_s": 3.0, "generate_s": 12.5}

    def list_image_models(self):
        return [{"key": "images/z-image-turbo", "model_type": "sd_cpp"}, {"key": "images/klein", "model_type": "sd_cpp"}]


def client_for(hub):
    app = FastAPI()
    app.include_router(images_router.router)
    app.state.brain_hub = hub
    return TestClient(app)


def test_generation():
    hub = FakeHub()
    response = client_for(hub).post("/api/v1/images/generations",
                                    json={"prompt": "a fox", "size": "1024x1024", "seed": 42, "client": "think"})
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == [{"b64_json": "AAAA", "seed": 42}] and body["timings"]["generate_s"] == 12.5
    model, request, on_busy, client = hub.calls[0]
    assert model is None and request["prompt"] == "a fox" and on_busy == "wait" and client == "think: image"


def test_models_marks_the_default(monkeypatch):
    monkeypatch.setattr("ai.modules.images.images_module.is_images_installed", lambda: True)
    models = client_for(FakeHub()).get("/api/v1/images/models").json()
    assert [m["default"] for m in models] == [True, False]


@pytest.mark.parametrize("error, status", [
    (ImageConfigError("The prompt is empty."), 400),
    (ModelNotFoundError("nope"), 404),
    (ModelBusyError("busy"), 409),
    (ImageEngineError("worker died"), 500),
])
def test_errors(error, status):
    response = client_for(FakeHub(error=error)).post("/api/v1/images/generations", json={"prompt": "x"})
    assert response.status_code == status and response.json()["detail"] == str(error)


@pytest.mark.parametrize("body", [{"prompt": "x", "response_format": "url"}, {"prompt": "x", "on_busy": "now"}])
def test_bad_options(body):
    assert client_for(FakeHub()).post("/api/v1/images/generations", json=body).status_code == 400


def test_relay_forwards_to_the_brain(monkeypatch):
    sent = []

    def fake_request(method, url, json=None, timeout=None, headers=None):
        sent.append((method, url, json, headers))
        return SimpleNamespace(status_code=200, json=lambda: {"data": [], "model": "m"})

    import httpx
    monkeypatch.setattr(httpx, "request", fake_request)
    hub = FakeHub(relay_url="http://brain:9999")
    response = client_for(hub).post("/api/v1/images/generations", json={"prompt": "a fox"})
    assert response.status_code == 200 and not hub.calls
    method, url, body, headers = sent[0]
    assert url == "http://brain:9999/api/v1/images/generations" and body["prompt"] == "a fox"
    assert body["client"] and headers["x-jarvis-relayed"] == "1"
    assert headers["Accept-Language"]          # the Brain Server answers in the user's language


def test_relay_error_is_passed_on(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "request", lambda *a, **k: SimpleNamespace(
        status_code=409, json=lambda: {"detail": "busy"}, text=""))
    response = client_for(FakeHub(relay_url="http://brain:9999")).post("/api/v1/images/generations", json={"prompt": "x"})
    assert response.status_code == 409 and response.json()["detail"] == "Brain Server http://brain:9999: busy"


def test_relayed_twice_is_refused():
    response = client_for(FakeHub(relay_url="http://brain:9999")).post(
        "/api/v1/images/generations", json={"prompt": "x"}, headers={"x-jarvis-relayed": "1"})
    assert response.status_code == 508
