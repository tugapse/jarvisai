"""
Model config editing from the web (/api/v1/model-configs/{key}): writes go to the user folder,
because the system folder is rewritten from the shipped templates on every start.
"""

from optional_deps import require

require("fastapi")

import json

import pytest
from fastapi.testclient import TestClient

from ai.modules.server.app import create_app


@pytest.fixture
def client(hub, auth, paired, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    return TestClient(create_app(hub, {}, auth=auth), client=("127.0.0.1", 50000), headers=paired)


def config(**props):
    return {"model_name": "Mine", "model_type": "gguf", "model_properties": {"n_ctx": 4096, **props}}


def test_read_a_system_config(client):
    r = client.get("/api/v1/model-configs/small").json()
    assert r["key"] == "small" and r["source"] == "system" and r["has_default"] is False
    assert r["content"]["model_type"] == "gguf"


def test_saving_a_system_config_writes_a_user_copy(client, folders):
    user, system = folders
    before = (system / "small.json").read_text()
    r = client.put("/api/v1/model-configs/small", json={"content": config(custom=1)})
    assert r.status_code == 200 and r.json()["source"] == "user" and r.json()["has_default"] is True
    assert json.loads((user / "small.json").read_text()) == config(custom=1)
    assert (system / "small.json").read_text() == before
    listed = {c["key"]: c for c in client.get("/api/v1/model-configs").json()}
    assert (listed["small"]["source"], listed["small"]["has_default"], listed["small"]["model_name"]) == ("user", True, "Mine")
    assert (listed["big"]["source"], listed["big"]["has_default"]) == ("system", False)


def test_create_in_a_subfolder_and_delete(client, folders):
    user, _ = folders
    r = client.post("/api/v1/model-configs", json={"key": "chat/tiny", "content": config()})
    assert r.status_code == 201 and (user / "chat" / "tiny.json").is_file()
    assert "chat/tiny" in [c["key"] for c in client.get("/api/v1/model-configs").json()]
    assert client.post("/api/v1/model-configs", json={"key": "small", "content": config()}).status_code == 409
    r = client.delete("/api/v1/model-configs/chat/tiny")
    assert r.status_code == 200 and r.json()["reverted"] is False and not (user / "chat" / "tiny.json").exists()
    assert client.delete("/api/v1/model-configs/chat/tiny").status_code == 404


def test_delete_a_user_copy_reverts_to_the_default(client, folders):
    user, system = folders
    assert client.delete("/api/v1/model-configs/small").status_code == 409  # built-in only
    client.put("/api/v1/model-configs/small", json={"content": config()})
    r = client.delete("/api/v1/model-configs/small")
    assert r.status_code == 200 and r.json()["reverted"] is True
    assert (system / "small.json").is_file() and not (user / "small.json").exists()


@pytest.mark.parametrize("content,message", [
    ([], "JSON object"),
    ({"model_properties": {}}, "model_type"),
    ({"model_type": "gguf", "model_properties": []}, "model_properties"),
    ({"model_type": "gguf", "model_properties": {"n_ctx": "big"}}, "n_ctx"),
    ({"model_type": "gguf", "model_properties": {"temperature": "hot"}}, "temperature"),
])
def test_validation(client, folders, content, message):
    r = client.put("/api/v1/model-configs/small", json={"content": content})
    assert r.status_code == 400 and any(message in m for m in r.json()["detail"])
    assert not (folders[0] / "small.json").exists()


@pytest.mark.parametrize("key", ["../x", "a/../../x", "Upper", "a b", "chat/"])
def test_bad_keys(client, key):
    assert client.post("/api/v1/model-configs", json={"key": key, "content": config()}).status_code == 400


def test_needs_a_paired_device(hub, auth, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    remote = TestClient(create_app(hub, {}, auth=auth), client=("192.168.1.50", 50000))
    assert remote.put("/api/v1/model-configs/small", json={"content": config()}).status_code == 401


def jarvis_config(server_model="agents/lite"):
    return {"model_name": "Laptop", "model_type": "jarvis",
            "model_properties": {"base_url": "http://brain:9999", "server_model": server_model}}


def test_a_brain_server_refuses_jarvis_client_configs(client, folders):
    r = client.post("/api/v1/model-configs", json={"key": "default", "content": jarvis_config()})
    assert r.status_code == 400 and any("client" in m for m in r.json()["detail"])
    r = client.put("/api/v1/model-configs/small", json={"content": jarvis_config()})
    assert r.status_code == 400
    assert not (folders[0] / "default.json").exists() and not (folders[0] / "small.json").exists()


def test_relay_changes_only_this_machines_files(client, hub, folders, monkeypatch):
    import httpx
    hub.relay_url = "http://brain:9999"
    hub._relay_cache = ("cached",)
    monkeypatch.setattr(httpx, "request", lambda *a, **k: pytest.fail("a relay must not change the Brain Server"))
    r = client.post("/api/v1/model-configs", json={"key": "laptop", "content": jarvis_config()})
    assert r.status_code == 201 and r.json()["warnings"] == []
    assert json.loads((folders[0] / "laptop.json").read_text())["model_type"] == "jarvis"
    assert hub._relay_cache is None  # the next listing reads again
    assert client.get("/api/v1/model-configs/laptop").json()["content"] == jarvis_config()
    r = client.put("/api/v1/model-configs/small", json={"content": jarvis_config("big")})
    assert r.status_code == 200 and (folders[0] / "small.json").is_file()
    assert client.delete("/api/v1/model-configs/laptop").status_code == 200
    assert not (folders[0] / "laptop.json").exists()


def test_relay_warns_about_a_jarvis_config_without_base_url(client, hub, folders):
    hub.relay_url = "http://brain:9999"
    content = {"model_type": "jarvis", "model_properties": {"server_model": "small"}}
    r = client.post("/api/v1/model-configs", json={"key": "laptop", "content": content})
    assert r.status_code == 201 and any("base_url" in w for w in r.json()["warnings"])


def test_relay_lists_the_brain_servers_models_then_its_own(hub, folders, monkeypatch):
    (folders[0] / "laptop.json").write_text(json.dumps(jarvis_config("small")))
    hub.relay_url = "http://brain:9999"
    monkeypatch.setattr(hub, "_relay_get", lambda path, params=None: [
        {"key": "small", "model_type": "gguf", "loadable": True}])
    listing = hub.list_model_configs()
    assert [(c["key"], c["origin"], c["loadable"]) for c in listing] == [
        ("small", "brain", True), ("big", "local", False), ("laptop", "local", False), ("small", "local", False)]
    laptop = next(c for c in listing if c["key"] == "laptop")
    assert laptop["source"] == "user" and laptop["server_model"] == "small"
    assert hub.list_available_models() == ["small"]  # chats still go to the Brain Server's models


def test_a_brain_server_lists_its_own_files(hub):
    assert {(c["key"], c["origin"]) for c in hub.list_model_configs()} == {("small", "local"), ("big", "local")}
