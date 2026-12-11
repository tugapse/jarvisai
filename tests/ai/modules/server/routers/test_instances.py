"""/api/v1/instances: the process registry for paired devices."""

from optional_deps import require

require("fastapi")

import os

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.modules.server.routers.auth import require_device
from ai.modules.server.routers.instances import router

ME = str(os.getpid())
INSTANCES = [
    {"pid": ME, "mode": "server", "started": "2026-12-05 10:00:00", "model": "default",
     "activity": "busy: 1 generating, 1 queued", "endpoint": "http://127.0.0.1:9999"},
    {"pid": "4321", "mode": "knowledge", "cwd": "/home/u/Code/ai", "command": "ai knowledge build",
     "started": "2026-12-05 10:01:00", "activity": "[2/9] docs a.py", "waiting": "server"},
]


class Hub:
    def slot_usage(self):
        return {"generating": 1, "queued": 1}


def client(monkeypatch, hub=None):
    monkeypatch.setattr("ai.cli.ps.running_instances", lambda exclude_pid=None: [dict(i) for i in INSTANCES])
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[require_device] = lambda: {"device_id": "d", "name": "laptop"}
    app.state.brain_hub = hub
    return TestClient(app)


def test_lists_the_instances_with_display_fields(monkeypatch):
    body = client(monkeypatch, Hub()).get("/api/v1/instances").json()
    assert body["server_pid"] == ME and body["slot"] == {"generating": 1, "queued": 1}
    server, build = body["instances"]
    assert server["self"] is True and build["self"] is False
    assert build["activity_text"] == "waiting for server · [2/9] docs a.py"
    assert build["cwd"] == "/home/u/Code/ai" and build["uptime"] != "?"


def test_without_a_hub_slot_is_null(monkeypatch):
    assert client(monkeypatch).get("/api/v1/instances").json()["slot"] is None
