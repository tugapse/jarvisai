"""``ai models status|load|unload``: finding the local server and talking to it with its token."""

import os

import pytest

from ai.services import local_server
from ai.services.server_control import ServerControl, ServerControlError, pick_server

A = {"pid": "100", "mode": "server", "endpoint": "http://127.0.0.1:9999", "activity": "idle (small)"}
B = {"pid": "200", "mode": "server", "endpoint": "http://127.0.0.1:19999", "activity": "idle (no model)"}


class Response:
    def __init__(self, status_code=200, body=None, text=""):
        self.status_code, self.body, self.text = status_code, body, text

    def json(self):
        if self.body is None:
            raise ValueError("no json")
        return self.body


class Recorder:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, method, url, headers=None, json=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "json": json, "timeout": timeout})
        reply = self.responses.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class TestPickServer:
    def test_none_running(self):
        with pytest.raises(ServerControlError, match="No JARVIS server"):
            pick_server([])

    def test_the_only_one(self):
        assert pick_server([A]) is A

    def test_several_need_a_choice(self):
        with pytest.raises(ServerControlError, match="--server"):
            pick_server([A, B])

    @pytest.mark.parametrize("target", ["19999", "http://127.0.0.1:19999", "http://127.0.0.1:19999/"])
    def test_by_port_or_endpoint(self, target):
        assert pick_server([A, B], target) is B

    def test_unknown_target(self):
        with pytest.raises(ServerControlError, match="No JARVIS server at '1234'"):
            pick_server([A, B], "1234")


class TestServerControl:
    def test_load_sends_the_token_and_waits_without_timeout(self):
        http = Recorder(Response(body={"status": "loaded", "model": "agents/lite", "previous": "small"}))
        result = ServerControl(A, token="tok", request=http).load(" agents/lite ", "force")
        assert result["model"] == "agents/lite"
        call = http.calls[0]
        assert call["method"] == "POST" and call["url"] == "http://127.0.0.1:9999/api/v1/model/load"
        assert call["headers"]["Authorization"] == "Bearer tok"
        assert call["json"] == {"model": "agents/lite", "on_busy": "force"} and call["timeout"] is None

    def test_unload(self):
        http = Recorder(Response(body={"status": "unloaded", "model": "small"}))
        assert ServerControl(A, token="tok", request=http).unload()["model"] == "small"
        assert http.calls[0]["url"].endswith("/api/v1/model/unload")
        assert http.calls[0]["json"] is None  # no body: every loaded model

    def test_unload_one_model(self):
        http = Recorder(Response(body={"status": "unloaded", "model": "small", "models": ["big"]}))
        assert ServerControl(A, token="tok", request=http).unload(" small ")["models"] == ["big"]
        assert http.calls[0]["json"] == {"model": "small"}

    def test_status_needs_no_token_and_adds_the_activity(self):
        http = Recorder(Response(body={"model": "small", "loaded": True, "available": ["small"]}))
        status = ServerControl(A, token=None, request=http).status()
        assert status["activity"] == "idle (small)" and "Authorization" not in http.calls[0]["headers"]

    def test_no_token_means_an_older_server(self):
        with pytest.raises(ServerControlError, match="no local token"):
            ServerControl(A, token=None, request=Recorder()).load("small")

    def test_server_errors_carry_their_detail(self):
        http = Recorder(Response(409, {"detail": "Model 'small' is in use by 1 chat"}))
        with pytest.raises(ServerControlError, match="in use by 1 chat"):
            ServerControl(A, token="tok", request=http).load("big", "fail")

    def test_refused_token(self):
        http = Recorder(Response(401, {"detail": "Unknown or revoked device. Pair again."}))
        with pytest.raises(ServerControlError, match="restart the server"):
            ServerControl(A, token="old", request=http).unload()

    def test_not_answering(self):
        with pytest.raises(ServerControlError, match="not answering"):
            ServerControl(A, token="tok", request=Recorder(ConnectionError("refused"))).status()

    def test_unknown_on_busy(self):
        with pytest.raises(ValueError):
            ServerControl(A, token="tok", request=Recorder()).load("small", "maybe")


class TestTokenFiles:
    def test_read_the_token_of_a_server(self, tmp_path):
        (tmp_path / "100.token").write_text("secret\n")
        assert local_server.read_local_token(A, str(tmp_path)) == "secret"
        assert local_server.read_local_token(B, str(tmp_path)) is None

    def test_stale_tokens_are_removed(self, tmp_path, monkeypatch):
        for name in ("100.token", "200.token", "100.pid", "notes.token"):
            (tmp_path / name).write_text("x")
        monkeypatch.setattr(local_server.ProcessManager, "is_process_running", staticmethod(lambda pid: pid == 100))
        local_server.remove_stale_tokens(str(tmp_path))
        assert sorted(os.listdir(tmp_path)) == ["100.pid", "100.token", "notes.token"]
