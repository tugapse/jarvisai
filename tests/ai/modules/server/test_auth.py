"""
Device pairing and protected routes: the real app, AuthService and cookie handling.
"""

from optional_deps import assert_private_mode, require

require("fastapi")

import json
import os

import pytest
from fastapi.testclient import TestClient

from ai.modules.server.app import create_app
from ai.modules.server.services.auth import AuthService, FAILURES_PER_MINUTE, PAIRING_TTL

LAN = ("192.168.1.50", 50000)   # a browser on another machine of the LAN
WEB = {"X-Jarvis-Client": "web"}


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def auth(tmp_path, clock):
    return AuthService(None, devices_path=str(tmp_path / "srv" / "devices.json"),
                       audit_path=str(tmp_path / "audit.log"), clock=clock)


@pytest.fixture
def app(hub, auth, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    return create_app(hub, {}, auth=auth)


@pytest.fixture
def browser(app):
    """A browser-like client on the LAN: keeps cookies, sends no Authorization."""
    return TestClient(app, client=LAN, base_url="http://192.168.1.20:9999")


def pair(client, auth, name="laptop", **extra):
    started = client.post("/api/v1/auth/pair/start", json={"device_name": name}).json()
    code = auth.pairings[started["pairing_id"]]["code"]
    return client.post("/api/v1/auth/pair/finish", json={"pairing_id": started["pairing_id"], "code": code, **extra})


def audit_events(auth):
    return [json.loads(line)["event"] for line in open(auth.audit_path)]


class TestPairing:
    def test_code_is_printed_on_the_server_not_returned(self, browser, auth, capsys):
        started = browser.post("/api/v1/auth/pair/start", json={"device_name": "laptop"}).json()
        assert set(started) == {"pairing_id", "expires_in"} and started["expires_in"] == PAIRING_TTL
        code = auth.pairings[started["pairing_id"]]["code"]
        assert f"{code[:3]} {code[3:]}" in capsys.readouterr().out

    def test_pairing_sets_an_httponly_strict_cookie_and_no_token_in_body(self, browser, auth):
        r = pair(browser, auth)
        assert r.status_code == 200 and "token" not in r.json()
        cookie = r.headers["set-cookie"].lower()
        assert "jarvis_session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
        assert "path=/api" in cookie
        assert browser.get("/api/v1/auth/me").json()["name"] == "laptop"

    def test_cli_can_ask_for_the_token_once(self, app, auth):
        cli = TestClient(app, client=LAN)
        token = pair(cli, auth, return_token=True).json()["token"]
        fresh = TestClient(app, client=LAN)
        assert fresh.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    def test_device_file_holds_only_the_hash_and_is_private(self, app, auth):
        token = pair(TestClient(app, client=LAN), auth, return_token=True).json()["token"]
        text = open(auth.store.path).read()
        assert token not in text and "token_hash" in text
        assert_private_mode(auth.store.path)

    def test_wrong_code_is_401_and_five_wrong_codes_void_the_pairing(self, browser, auth):
        started = browser.post("/api/v1/auth/pair/start", json={"device_name": "x"}).json()
        code = auth.pairings[started["pairing_id"]]["code"]
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            r = browser.post("/api/v1/auth/pair/finish", json={"pairing_id": started["pairing_id"], "code": wrong})
            assert r.status_code == 401
        r = browser.post("/api/v1/auth/pair/finish", json={"pairing_id": started["pairing_id"], "code": code})
        assert r.status_code == 404  # voided: the right code no longer works

    def test_expired_pairing_is_410(self, browser, auth, clock):
        started = browser.post("/api/v1/auth/pair/start", json={"device_name": "x"}).json()
        code = auth.pairings[started["pairing_id"]]["code"]
        clock.now += PAIRING_TTL + 1
        r = browser.post("/api/v1/auth/pair/finish", json={"pairing_id": started["pairing_id"], "code": code})
        assert r.status_code == 410

    def test_pairing_is_audited(self, browser, auth):
        pair(browser, auth)
        assert audit_events(auth)[:2] == ["pair_start", "pair_ok"]


class TestProtectedRoutes:
    @pytest.mark.parametrize("method,url", [
        ("post", "/api/v1/shutdown"), ("post", "/api/v1/model/unload"),
        ("delete", "/api/v1/sessions/x.json"), ("put", "/api/v1/sessions/x.json/title"),
        ("post", "/api/v1/prompts"), ("delete", "/api/v1/prompts/x"),
        ("get", "/api/v1/agent/pipelines"), ("get", "/api/v1/auth/devices"),
        ("get", "/api/v1/instances"),
    ])
    def test_unpaired_is_401(self, browser, method, url):
        assert getattr(browser, method)(url, headers=WEB).status_code == 401

    @pytest.mark.parametrize("url", ["/api/health", "/api/v1/model-configs", "/api/v1/stats",
                                     "/api/v1/sessions", "/api/v1/prompts", "/api/v1/brain"])
    def test_reads_stay_open(self, browser, url):
        assert browser.get(url).status_code == 200

    def test_paired_device_sees_the_instances(self, browser, auth):
        pair(browser, auth)
        r = browser.get("/api/v1/instances")
        assert r.status_code == 200 and isinstance(r.json()["instances"], list)

    def test_chat_stays_open(self, browser):
        r = browser.post("/api/v1/chat/completions", json={
            "model": "small", "messages": [{"role": "user", "content": "hi"}]})
        assert r.status_code == 200

    def test_cookie_without_client_header_is_403_on_changes(self, browser, auth):
        pair(browser, auth)
        assert browser.post("/api/v1/model/unload").status_code == 403
        assert browser.post("/api/v1/model/unload", headers=WEB).status_code == 200
        assert browser.get("/api/v1/auth/devices").status_code == 200  # reads need no header

    def test_untrusted_network_is_403_even_when_paired(self, app, auth):
        token = pair(TestClient(app, client=LAN), auth, return_token=True).json()["token"]
        outside = TestClient(app, client=("8.8.8.8", 1234))
        r = outside.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 403 and "denied_network" in audit_events(auth)

    @pytest.mark.parametrize("method,url", [
        ("get", "/api/health"), ("get", "/api/v1/sessions"), ("get", "/api/v1/prompts"),
        ("get", "/api/v1/model-configs"), ("get", "/api/v1/stats"), ("get", "/"), ("get", "/api/v1/brain"),
        ("post", "/api/v1/chat/completions"),
    ])
    def test_untrusted_network_is_403_on_every_route(self, app, method, url):
        outside = TestClient(app, client=("8.8.8.8", 1234))
        kwargs = {"json": {"model": "small", "messages": [{"role": "user", "content": "hi"}]}} if method == "post" else {}
        assert getattr(outside, method)(url, **kwargs).status_code == 403

    def test_untrusted_network_cannot_start_pairing(self, app):
        outside = TestClient(app, client=("8.8.8.8", 1234))
        assert outside.post("/api/v1/auth/pair/start", json={}).status_code == 403

    def test_failed_attempts_are_rate_limited(self, browser):
        bad = {"Authorization": "Bearer nope"}
        codes = [browser.get("/api/v1/auth/me", headers=bad).status_code for _ in range(FAILURES_PER_MINUTE + 1)]
        assert codes[:FAILURES_PER_MINUTE] == [401] * FAILURES_PER_MINUTE and codes[-1] == 429

    def test_rate_limit_clears_after_a_minute(self, browser, clock):
        bad = {"Authorization": "Bearer nope"}
        for _ in range(FAILURES_PER_MINUTE):
            browser.get("/api/v1/auth/me", headers=bad)
        clock.now += 61
        assert browser.get("/api/v1/auth/me", headers=bad).status_code == 401


class TestDevices:
    def test_expired_device_is_401_and_use_renews_it(self, browser, auth, clock):
        pair(browser, auth)
        first = browser.get("/api/v1/auth/me").json()["expires_at"]
        clock.now += 2 * 3600
        renewed = browser.get("/api/v1/auth/me").json()["expires_at"]
        assert renewed > first
        clock.now = renewed + 1
        assert browser.get("/api/v1/auth/me").status_code == 401

    def test_list_and_revoke_another_device(self, app, browser, auth):
        pair(browser, auth, name="laptop")
        other = TestClient(app, client=LAN)
        other_token = pair(other, auth, name="phone", return_token=True).json()["token"]
        devices = browser.get("/api/v1/auth/devices").json()
        assert [(d["name"], d["current"]) for d in devices] == [("laptop", True), ("phone", False)]
        phone = devices[1]["device_id"]
        assert browser.delete(f"/api/v1/auth/devices/{phone}", headers=WEB).json() == {"status": "revoked"}
        assert other.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_token}"}).status_code == 401
        assert browser.delete(f"/api/v1/auth/devices/{phone}", headers=WEB).status_code == 404

    def test_logout_revokes_this_device(self, browser, auth):
        pair(browser, auth)
        assert browser.post("/api/v1/auth/logout", headers=WEB).status_code == 200
        assert browser.get("/api/v1/auth/me").status_code == 401
        assert auth.store.devices == {}

    def test_devices_survive_a_restart(self, app, auth, tmp_path, clock):
        token = pair(TestClient(app, client=LAN), auth, return_token=True).json()["token"]
        reloaded = AuthService(None, devices_path=auth.store.path, audit_path=auth.audit_path, clock=clock)
        assert reloaded.authenticate("127.0.0.1", "GET", None, f"Bearer {token}", None)["name"] == "laptop"


class TestCors:
    def test_only_configured_origins_get_cors_headers(self, browser):
        ok = browser.options("/api/v1/auth/me", headers={
            "Origin": "http://localhost:4200", "Access-Control-Request-Method": "GET"})
        assert ok.headers.get("access-control-allow-origin") == "http://localhost:4200"
        assert ok.headers.get("access-control-allow-credentials") == "true"
        evil = browser.options("/api/v1/auth/me", headers={
            "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
        assert "access-control-allow-origin" not in evil.headers

    def test_same_host_other_port_is_allowed(self, app):
        lan = TestClient(app, client=LAN, base_url="http://192.168.1.20:9999")
        r = lan.options("/api/v1/auth/me", headers={
            "Origin": "http://192.168.1.20:4200", "Access-Control-Request-Method": "GET"})
        assert r.headers.get("access-control-allow-origin") == "http://192.168.1.20:4200"
        other = lan.options("/api/v1/auth/me", headers={
            "Origin": "http://192.168.1.99:4200", "Access-Control-Request-Method": "GET"})
        assert "access-control-allow-origin" not in other.headers


class TestSessionsPerBrowser:
    """Until it pairs, a browser only sees (and continues) the chat sessions it created."""

    @staticmethod
    def chat(client, session_id, headers=WEB):
        return client.post("/api/v1/chat/completions", headers=headers, json={
            "model": "small", "session_id": session_id, "messages": [{"role": "user", "content": "hi"}]})

    @staticmethod
    def ids(client):
        return [s["session_id"] for s in client.get("/api/v1/sessions").json()["sessions"]]

    def test_browser_gets_a_client_id_cookie(self, browser):
        browser.get("/api/health")
        assert browser.cookies.get("jarvis_client")

    def test_unpaired_browsers_only_see_their_own_sessions(self, app, auth):
        a = TestClient(app, client=LAN, base_url="http://192.168.1.20:9999")
        b = TestClient(app, client=LAN, base_url="http://192.168.1.20:9999")
        assert self.chat(a, "from-a").status_code == 200
        assert self.chat(b, "from-b").status_code == 200

        assert self.ids(a) == ["from-a"] and self.ids(b) == ["from-b"]
        assert a.get("/api/v1/sessions/from-a").status_code == 200
        assert b.get("/api/v1/sessions/from-a").status_code == 404
        assert "owner" not in a.get("/api/v1/sessions/from-a").json()
        assert self.chat(b, "from-a").status_code == 403

        pair(b, auth)
        assert sorted(self.ids(b)) == ["from-a", "from-b"]
        assert b.get("/api/v1/sessions/from-a").status_code == 200
        assert self.chat(b, "from-a").status_code == 200

    def test_cookieless_clients_keep_working(self, app):
        """jarvis CLI clients and relays send no cookie: chat works as before, but they list nothing."""
        cli = TestClient(app, client=LAN, base_url="http://192.168.1.20:9999", cookies=None)
        r = cli.post("/api/v1/chat/completions", json={
            "model": "small", "session_id": "cli", "messages": [{"role": "user", "content": "hi"}]})
        assert r.status_code == 200


class TestLocalBrowser:
    """A browser on the server's own machine needs no pairing (SERVER_TRUST_LOCALHOST)."""

    LOOPBACK = ("127.0.0.1", 50000)

    def local(self, app, base_url="http://localhost:9999", **kwargs):
        return TestClient(app, client=self.LOOPBACK, base_url=base_url, **kwargs)

    @pytest.mark.parametrize("base_url", ["http://localhost:9999", "http://127.0.0.1:9999", "http://[::1]:9999",
                                          "http://localhost"])
    def test_loopback_browser_is_the_local_device(self, app, base_url):
        me = self.local(app, base_url).get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["device_id"] == "local" and me.json()["local"] is True

    def test_local_browser_can_use_protected_routes(self, app):
        client = self.local(app)
        assert client.get("/api/v1/instances").status_code == 200
        assert client.get("/api/v1/auth/devices").status_code == 200

    def test_local_changes_still_need_the_client_header(self, app):
        """Any page open in this machine's browser could send a simple cross-site form."""
        client = self.local(app)
        assert client.delete("/api/v1/sessions/x.json").status_code == 403
        assert client.delete("/api/v1/sessions/x.json", headers=WEB).status_code != 403

    def test_dns_rebinding_host_is_not_local(self, app):
        """A remote page whose name resolves to 127.0.0.1 still sends its own Host."""
        assert self.local(app, "http://evil.example:9999").get("/api/v1/auth/me").status_code == 401

    @pytest.mark.parametrize("header", ["X-Forwarded-For", "Forwarded", "X-Real-IP", "X-Forwarded-Host"])
    def test_proxied_requests_are_not_local(self, app, header):
        """A reverse proxy on this machine must not pass remote requests off as local."""
        r = self.local(app).get("/api/v1/auth/me", headers={header: "192.168.1.50"})
        assert r.status_code == 401

    def test_lan_browser_naming_localhost_is_not_local(self, app):
        lan = TestClient(app, client=LAN, base_url="http://localhost:9999")
        assert lan.get("/api/v1/auth/me").status_code == 401

    def test_can_be_turned_off(self, hub, tmp_path, monkeypatch, clock):
        monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
        from ai.config import ProgramSetting
        strict = AuthService({ProgramSetting.SERVER_TRUST_LOCALHOST: False},
                             devices_path=str(tmp_path / "d.json"), audit_path=str(tmp_path / "a.log"), clock=clock)
        client = self.local(create_app(hub, {}, auth=strict))
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_stale_cookie_does_not_lock_this_machine_out(self, app):
        client = self.local(app)
        client.cookies.set("jarvis_session", "revoked-token", path="/api")
        assert client.get("/api/v1/auth/me").json()["device_id"] == "local"

    def test_paired_device_on_localhost_stays_itself(self, app, auth):
        client = self.local(app)
        pair(client, auth, name="desk")
        assert client.get("/api/v1/auth/me").json()["name"] == "desk"

    def test_logout_is_harmless(self, app):
        client = self.local(app)
        r = client.post("/api/v1/auth/logout", headers=WEB)
        assert r.status_code == 200 and r.json()["status"] == "local"
        assert client.get("/api/v1/auth/me").status_code == 200

    def test_local_browser_sees_every_session(self, app):
        lan = TestClient(app, client=LAN, base_url="http://192.168.1.20:9999")
        TestSessionsPerBrowser.chat(lan, "from-lan")
        assert "from-lan" in TestSessionsPerBrowser.ids(self.local(app))

    def test_cli_only_routes_stay_cli_only(self, app):
        r = self.local(app).post("/api/v1/agent/attached", headers=WEB, json={
            "session_id": "s", "cwd": "/tmp", "pipeline": "p", "model": "m", "pid": 1})
        assert r.status_code == 403
