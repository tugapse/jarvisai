"""
Sessions attached from this machine's CLI (``ai agent``): the hub, and the /api/v1/agent/attached
routes the CLI and the web client use.
"""

from optional_deps import require

require("fastapi")

import json
import threading

import pytest
from fastapi.testclient import TestClient

from ai.modules.server.app import create_app
from ai.modules.server.services.agent_runs import AgentApiError
from ai.modules.server.services.attached_sessions import ATTACH_TTL, AttachedSessionHub


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Totp:
    enabled = True

    def verify(self, code):
        return code == "123456"


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def sessions(clock):
    return AttachedSessionHub(lambda: {"execute_command"}, totp=Totp(), clock=clock)


class TestHub:
    def test_register_list_and_detach(self, sessions):
        s = sessions.register("sid", "/work", "default.json", "qwen", 42)
        [info] = sessions.list()
        assert info["attach_id"] == s.attach_id and info["pipeline"] == "default" and info["busy"] is False
        assert sessions.is_attached("sid") and not sessions.is_attached("other")
        sessions.detach(s.attach_id)
        assert sessions.list() == [] and s.closed

    def test_register_needs_session_and_cwd(self, sessions):
        with pytest.raises(AgentApiError) as e:
            sessions.register("", "/work")
        assert e.value.status == 400

    def test_expires_without_heartbeat(self, sessions, clock):
        s = sessions.register("sid", "/work")
        clock.now += ATTACH_TTL - 1
        sessions.push(s.attach_id, [])  # heartbeat
        clock.now += ATTACH_TTL - 1
        assert sessions.list()
        clock.now += 2
        assert sessions.list() == [] and s.closed
        with pytest.raises(AgentApiError) as e:
            sessions.get(s.attach_id)
        assert e.value.status == 404

    def test_events_get_seq_and_track_busy_and_permissions(self, sessions):
        s = sessions.register("sid", "/work")
        sessions.push(s.attach_id, [{"type": "user", "text": "hi", "seq": 99}])
        assert s.busy and s.info()["turn_seq"] == 1
        sessions.push(s.attach_id, [{"type": "permission", "request_id": "r1", "tool": "execute_command"},
                                    {"type": "permission", "request_id": "r2", "tool": "read_file"}])
        assert {p["request_id"]: p["needs_totp"] for p in s.info()["pending_permissions"]} == {"r1": True, "r2": False}
        sessions.push(s.attach_id, [{"type": "permission_answered", "request_id": "r2"}, {"type": "done"}])
        events, closed = s.events_after(0, 0)
        assert [e["seq"] for e in events] == [1, 2, 3, 4, 5] and not closed
        assert not s.busy and s.pending == {}
        assert [e["seq"] for e in s.events_after(3, 0)[0]] == [4, 5]

    def test_message_goes_to_the_inbox_once_idle(self, sessions):
        s = sessions.register("sid", "/work")
        sessions.send_message(s.attach_id, "do it")
        assert s.busy
        with pytest.raises(AgentApiError) as e:
            sessions.send_message(s.attach_id, "again")
        assert e.value.status == 409
        assert sessions.take_inbox(s.attach_id, 0) == [{"type": "message", "text": "do it"}]
        assert sessions.take_inbox(s.attach_id, 0) == []

    def test_inbox_long_poll_wakes_on_command(self, sessions):
        s = sessions.register("sid", "/work")
        got = []
        t = threading.Thread(target=lambda: got.extend(sessions.take_inbox(s.attach_id, 5)))
        t.start()
        sessions.cancel(s.attach_id)
        t.join(5)
        assert got == [{"type": "cancel"}]

    def test_permission_answer_rules(self, sessions):
        s = sessions.register("sid", "/work")
        sessions.push(s.attach_id, [{"type": "permission", "request_id": "r1", "tool": "execute_command"},
                                    {"type": "permission", "request_id": "r2", "tool": "read_file"}])
        with pytest.raises(AgentApiError) as e:
            sessions.answer_permission(s.attach_id, "nope", "yes")
        assert e.value.status == 404
        with pytest.raises(AgentApiError) as e:
            sessions.answer_permission(s.attach_id, "r1", "yes")
        assert e.value.status == 401
        with pytest.raises(AgentApiError) as e:
            sessions.answer_permission(s.attach_id, "r1", "yes", "000000")
        assert e.value.status == 401
        assert sessions.answer_permission(s.attach_id, "r1", "always", "123456") == "yes"
        assert sessions.answer_permission(s.attach_id, "r2", "always") == "always"
        assert sessions.take_inbox(s.attach_id, 0) == [
            {"type": "permission", "request_id": "r1", "decision": "yes"},
            {"type": "permission", "request_id": "r2", "decision": "always"}]

    def test_session_switch_is_an_event(self, sessions):
        s = sessions.register("sid", "/work")
        sessions.update(s.attach_id, session_id="sid2")
        assert s.session_id == "sid2" and sessions.is_attached("sid2") and not sessions.is_attached("sid")
        assert s.events_after(0, 0)[0][-1]["type"] == "session"


@pytest.fixture
def app(hub, auth, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    return create_app(hub, {}, auth=auth)


@pytest.fixture
def cli(app, auth):
    """This machine's CLI: loopback and the local token."""
    return TestClient(app, client=("127.0.0.1", 50000), headers={"Authorization": f"Bearer {auth.local_token}"})


@pytest.fixture
def web(app, paired):
    return TestClient(app, client=("127.0.0.1", 50001), headers=paired)


BASE = "/api/v1/agent/attached"


def sse(response):
    return [json.loads(line[6:]) for line in response.iter_lines()
            if line.startswith("data: ") and line != "data: [DONE]"]


class TestRoutes:
    def test_only_the_local_cli_attaches(self, web):
        assert web.post(BASE, json={"session_id": "s", "cwd": "/w"}).status_code == 403

    def test_cli_and_web_round_trip(self, cli, web):
        attach_id = cli.post(BASE, json={"session_id": "s", "cwd": "/w", "pipeline": "default"}).json()["attach_id"]
        [listed] = web.get(BASE).json()
        assert listed["session_id"] == "s" and listed["cwd"] == "/w"

        cli.post(f"{BASE}/{attach_id}/events", json={"events": [
            {"type": "user", "text": "hi", "data": {"origin": "cli"}}, {"type": "token", "text": "he"},
            {"type": "done", "reason": "done"}]})

        assert web.post(f"{BASE}/{attach_id}/message", json={"text": "next"}).json() == {"status": "sent"}
        assert web.post(f"{BASE}/{attach_id}/message", json={"text": "more"}).status_code == 409
        assert cli.get(f"{BASE}/{attach_id}/inbox?wait=0").json() == [{"type": "message", "text": "next"}]

        # The web cannot use the CLI's side.
        assert web.get(f"{BASE}/{attach_id}/inbox?wait=0").status_code == 403
        assert web.post(f"{BASE}/{attach_id}/events", json={"events": []}).status_code == 403

        assert cli.delete(f"{BASE}/{attach_id}").json() == {"status": "ok"}
        with web.stream("GET", f"{BASE}/{attach_id}/events") as r:
            assert r.status_code == 404
        assert web.get(BASE).json() == []

    def test_events_stream_replays_and_ends_on_detach(self, cli, web, app):
        attach_id = cli.post(BASE, json={"session_id": "s", "cwd": "/w"}).json()["attach_id"]
        cli.post(f"{BASE}/{attach_id}/events", json={"events": [{"type": "user", "text": "a"},
                                                                {"type": "done", "reason": "done"}]})
        app.state.attached_sessions.get(attach_id).close()  # what a detach does, while streaming
        with web.stream("GET", f"{BASE}/{attach_id}/events?after=1") as r:
            got = sse(r)
        assert [(e["seq"], e["type"]) for e in got] == [(2, "done")]

    def test_permission_and_cancel_reach_the_inbox(self, cli, web):
        attach_id = cli.post(BASE, json={"session_id": "s", "cwd": "/w"}).json()["attach_id"]
        cli.post(f"{BASE}/{attach_id}/events", json={"events": [
            {"type": "permission", "request_id": "r1", "tool": "write_file", "params": {}}]})
        assert web.post(f"{BASE}/{attach_id}/permission",
                        json={"request_id": "r1", "decision": "yes"}).json() == {"status": "ok"}
        assert web.post(f"{BASE}/{attach_id}/cancel").json() == {"status": "cancelling"}
        assert cli.get(f"{BASE}/{attach_id}/inbox?wait=0").json() == [
            {"type": "permission", "request_id": "r1", "decision": "yes"}, {"type": "cancel"}]
