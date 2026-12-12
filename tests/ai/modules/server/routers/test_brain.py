"""/api/v1/brain: a summary of the machine that runs the models (no pairing, no folders)."""

from optional_deps import require

require("fastapi")

import subprocess
from types import SimpleNamespace

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.modules.server.routers.brain import router
from ai.services import gpu_advisor

INSTANCES = [
    {"pid": "1", "mode": "server", "cwd": "/secret/folder", "command": "ai server"},
    {"pid": "2", "mode": "chat", "cwd": "/home/u/x"},
    {"pid": "3", "mode": "chat"},
]
GPUS = [{"name": "RTX", "memory_used_mb": 9000, "memory_total_mb": 24576, "utilization_percent": 87, "temperature_c": 64}]


class Hub:
    relay_url = None
    current_model_id = "agents/default"
    agent_running = True

    def __init__(self, loaded=True):
        self.orchestrator = SimpleNamespace(llm=object() if loaded else None)

    def slot_usage(self):
        return {"generating": 1, "queued": 2}


def client(monkeypatch, hub):
    monkeypatch.setattr("ai.cli.ps.running_instances", lambda exclude_pid=None: [dict(i) for i in INSTANCES])
    monkeypatch.setattr(gpu_advisor, "local_gpus", lambda: [dict(g) for g in GPUS])
    app = FastAPI()
    app.include_router(router)
    app.state.brain_hub = hub
    return TestClient(app)


def test_local_server_reports_its_own_machine(monkeypatch):
    body = client(monkeypatch, Hub()).get("/api/v1/brain").json()
    assert body["relay"] is None and body["error"] is None
    brain = body["brain"]
    assert brain["model"] == "agents/default" and brain["loaded"] is True
    assert brain["slot"] == {"generating": 1, "queued": 2} and brain["agent_running"] is True
    assert brain["gpus"] == GPUS
    assert brain["instances"] == {"total": 3, "by_mode": {"chat": 2, "server": 1}}
    assert "/secret/folder" not in str(body)  # a summary only: no folders or commands


def test_no_model_loaded(monkeypatch):
    brain = client(monkeypatch, Hub(loaded=False)).get("/api/v1/brain").json()["brain"]
    assert brain["model"] is None and brain["loaded"] is False


def test_relay_asks_the_brain_server(monkeypatch):
    hub = Hub()
    hub.relay_url = "http://brain:9999"
    asked = []
    hub._relay_get = lambda path, params=None: asked.append(path) or {"relay": None, "brain": {"host": "brain"}}
    body = client(monkeypatch, hub).get("/api/v1/brain").json()
    assert asked == ["/api/v1/brain"]
    assert body == {"relay": "http://brain:9999", "brain": {"host": "brain"}, "error": None}


def test_relay_to_an_old_brain_server_says_to_update_it(monkeypatch):
    hub = Hub()
    hub.relay_url = "http://brain:9999"

    def old(path, params=None):
        request = httpx.Request("GET", f"http://brain:9999{path}")
        raise httpx.HTTPStatusError("404", request=request, response=httpx.Response(404, request=request))

    hub._relay_get = old
    body = client(monkeypatch, hub).get("/api/v1/brain").json()
    assert body["brain"] is None and "too old" in body["error"]


def test_relay_to_an_unreachable_brain_server(monkeypatch):
    hub = Hub()
    hub.relay_url = "http://brain:9999"

    def down(path, params=None):
        raise httpx.ConnectError("refused")

    hub._relay_get = down
    body = client(monkeypatch, hub).get("/api/v1/brain").json()
    assert body["brain"] is None and "did not answer" in body["error"]


def test_nvidia_gpus_reads_nvidia_smi(monkeypatch):
    out = "NVIDIA GeForce RTX 3090, 9000, 24576, 87, 64\nTesla T4, 10, 15360, [N/A], 40\n"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=out, stderr=""))
    gpus = gpu_advisor.nvidia_gpus()
    assert gpus[0] == {"name": "NVIDIA GeForce RTX 3090", "memory_used_mb": 9000, "memory_total_mb": 24576,
                       "utilization_percent": 87, "temperature_c": 64}
    assert gpus[1]["utilization_percent"] is None


def test_nvidia_gpus_without_nvidia_smi(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError("nvidia-smi")

    monkeypatch.setattr(subprocess, "run", missing)
    assert gpu_advisor.nvidia_gpus() == []


# --- POST /api/v1/brain/unload -------------------------------------------------------

import pytest
from ai.modules.server.routers.auth import require_device


class UnloadHub(Hub):
    def __init__(self, busy=False, relay=None):
        super().__init__()
        self.busy = busy
        self.relay_url = relay
        self.unloaded = []
        self.models = ["agents/default", "small"]

    @staticmethod
    def model_key(name):
        return name.lower()

    def loaded_models(self):
        return list(self.models)

    def model_busy(self, key):
        return self.busy

    def unload_brain(self, model_id=None):
        gone = [model_id] if model_id else list(self.models)
        self.unloaded += gone
        self.models = [m for m in self.models if m not in gone]
        return ", ".join(gone)

    def describe_usage(self, model_id=None):
        return "1 generating"


def unload_client(hub):
    app = FastAPI()
    app.include_router(router)
    app.state.brain_hub = hub
    app.dependency_overrides[require_device] = lambda: {"device_id": "t"}
    return TestClient(app)


def test_unload_frees_this_servers_model():
    hub = UnloadHub()
    body = unload_client(hub).post("/api/v1/brain/unload").json()
    assert body["model"] == "agents/default, small" and body["models"] == [] and len(hub.unloaded) == 2


def test_unload_one_model():
    hub = UnloadHub()
    body = unload_client(hub).post("/api/v1/brain/unload", json={"model": "small"}).json()
    assert body["model"] == "small" and body["models"] == ["agents/default"]


def test_unload_refused_while_in_use():
    hub = UnloadHub(busy=True)
    response = unload_client(hub).post("/api/v1/brain/unload")
    assert response.status_code == 409 and "1 generating" in response.json()["detail"] and not hub.unloaded


def test_relay_unloads_the_brain_servers_model(monkeypatch):
    calls = []

    def relay(url, method, path, prefix="", **kwargs):
        calls.append((url, method, prefix + path, kwargs.get("json")))
        return {"status": "unloaded", "model": "big", "models": ["small"]}
    monkeypatch.setattr("ai.modules.server.routers.model_configs._relay", relay)
    hub = UnloadHub(relay="http://brain:9999")
    client = unload_client(hub)
    body = client.post("/api/v1/brain/unload").json()
    assert calls == [("http://brain:9999", "POST", "/api/v1/model/unload", None)]
    assert body == {"status": "unloaded", "model": "big", "models": ["small"], "host": "http://brain:9999"}
    assert not hub.unloaded
    client.post("/api/v1/brain/unload", json={"model": "big"})
    assert calls[-1][3] == {"model": "big"}
