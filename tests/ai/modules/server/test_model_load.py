"""
``POST /api/v1/model/load`` and the local CLI token that lets ``ai models load|unload`` use the
protected routes without pairing.
"""

from optional_deps import assert_private_mode, require

require("fastapi")

import os

import pytest
from fastapi.testclient import TestClient

from ai.modules.server.app import create_app
from ai.modules.server.services.auth import LOCAL_DEVICE_ID


@pytest.fixture
def app(hub, auth, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    return create_app(hub, {}, auth=auth)


@pytest.fixture
def local(app, auth):
    """This machine's CLI: loopback address and the local token."""
    return TestClient(app, client=("127.0.0.1", 50000),
                      headers={"Authorization": f"Bearer {auth.local_token}"})


def load(client, model, **fields):
    return client.post("/api/v1/model/load", json={"model": model, **fields})


class TestLoad:
    def test_loads_a_config(self, local, hub, loads):
        response = load(local, "small")
        assert response.status_code == 200
        assert response.json() == {"status": "loaded", "model": "small", "previous": None, "models": ["small"],
                                   "evicted": []}
        assert hub.current_model_id == "small" and len(loads) == 1

    def test_loads_beside_another_model(self, local, hub, loads):
        hub.get_brain("small", "")
        assert load(local, "big").json() == {"status": "loaded", "model": "big", "previous": "small",
                                             "models": ["big", "small"], "evicted": []}
        assert loads[0].unloaded == 0 and hub.current_model_id == "big"

    def test_swaps_out_another_model_at_the_limit(self, local, hub, loads, single):
        hub.get_brain("small", "")
        assert load(local, "big").json() == {"status": "loaded", "model": "big", "previous": "small",
                                             "models": ["big"], "evicted": ["small"]}
        assert loads[0].unloaded == 1 and hub.current_model_id == "big"

    def test_the_loaded_model_is_left_alone(self, local, hub, loads):
        hub.get_brain("small", "the agent's prompt")
        assert load(local, "Small.json").json()["model"] == "small"
        assert len(loads) == 1 and hub.orchestrator.llm.system_prompt == "the agent's prompt"

    def test_unknown_config_is_404(self, local, hub):
        response = load(local, "nope")
        assert response.status_code == 404 and "not found" in response.json()["detail"]

    def test_failed_load_is_500(self, local, loads):
        loads.fail = RuntimeError("out of memory")
        response = load(local, "small")
        assert response.status_code == 500 and "out of memory" in response.json()["detail"]

    def test_no_wait_while_in_use_is_409(self, local, hub, loads, single):
        with hub.acquire("small", ""):
            response = load(local, "big", on_busy="fail")
        assert response.status_code == 409 and hub.current_model_id == "small"

    def test_unknown_on_busy_is_422(self, local):
        assert load(local, "small", on_busy="maybe").status_code == 422

    def test_needs_a_device(self, app, loads):
        anonymous = TestClient(app, client=("127.0.0.1", 50000))
        assert load(anonymous, "small").status_code == 401 and not loads


class TestLocalToken:
    def test_unload_with_the_local_token(self, local, hub, loads, tmp_path):
        hub.get_brain("small", "")
        assert local.post("/api/v1/model/unload").json() == {"status": "unloaded", "model": "small", "models": []}
        assert f'"device_id": "{LOCAL_DEVICE_ID}"' in (tmp_path / "audit.log").read_text()

    def test_refused_from_another_machine(self, app, auth, loads):
        lan = TestClient(app, client=("192.168.1.20", 50000),
                         headers={"Authorization": f"Bearer {auth.local_token}"})
        assert load(lan, "small").status_code == 401 and not loads

    def test_not_accepted_as_a_cookie(self, app, auth, loads):
        browser = TestClient(app, client=("127.0.0.1", 50000), headers={"X-Jarvis-Client": "web"},
                             cookies={"jarvis_session": auth.local_token})
        assert load(browser, "small").status_code == 401

    def test_wrong_token_is_refused(self, app, loads):
        other = TestClient(app, client=("127.0.0.1", 50000), headers={"Authorization": "Bearer nope"})
        assert load(other, "small").status_code == 401

    def test_published_only_for_the_user(self, auth, tmp_path):
        path = tmp_path / "pids" / "123.token"
        auth.publish_local_token(str(path))
        assert path.read_text() == auth.local_token
        assert_private_mode(path)

    def test_each_server_has_its_own(self, tmp_path):
        from ai.modules.server.services.auth import AuthService
        a = AuthService(None, devices_path=str(tmp_path / "d.json"), audit_path=str(tmp_path / "a.log"))
        b = AuthService(None, devices_path=str(tmp_path / "d.json"), audit_path=str(tmp_path / "a.log"))
        assert a.local_token != b.local_token and len(a.local_token) >= 32
