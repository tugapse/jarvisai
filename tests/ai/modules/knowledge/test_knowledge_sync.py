"""
ai knowledge sync: two machines exchange generated knowledge file by file, through the real
server routes (/api/v1/knowledge/sync/*).
"""

from optional_deps import assert_private_mode, require

require("fastapi")

import json
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.modules.knowledge import sync
from ai.modules.knowledge.builder import KnowledgeService, _sha
from ai.modules.knowledge.knowledge_module import KnowledgeModule
from ai.modules.knowledge.registry import KnowledgeRegistry
from ai.modules.server.routers.auth import require_device
from ai.modules.server.routers.knowledge import router
from ai.services.remote_server import RemoteServer, RemoteServerError, TokenStore, normalize_url

DOC = "## Purpose\n" + "This module does something useful for the tests and has enough words. " * 3


def make_project(path, files):
    for rel, text in files.items():
        p = path / "src" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return str(path)


def generate(service, project, kind, rel, content, sha, at):
    """Writes a generated file and its state entry, as a build would."""
    cfg = service.build_config(project)
    target = os.path.splitext(rel)[0] + (".md" if kind == "docs" else ".json")
    sync.write_files(cfg, kind, [{"rel": rel, "target": target, "sha": sha, "at": at, "content": content}])
    service.registry.set_build_config(project, source_root="src", extensions=["py"], output=cfg.output_dir)


def src_sha(project, rel):
    return _sha(os.path.join(project, "src", rel))


class Remote:
    """``remote.call`` over a TestClient, like RemoteServer over HTTP."""

    def __init__(self, client):
        self.client = client
        self.url = "http://test"

    def call(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise RemoteServerError(response.json().get("detail"))
        return response.json()


@pytest.fixture
def machines(tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path / "local-root"))
    files = {"a.py": "print('a')\n", "b.py": "print('b')\n", "c.py": "print('c')\n"}
    server_project = make_project(tmp_path / "server" / "proj", files)
    local_project = make_project(tmp_path / "local" / "proj", files)

    server_registry = KnowledgeRegistry(str(tmp_path / "server-registry.json"))
    server_registry.set_build_config(server_project, output=str(tmp_path / "server-out"), source_root="src",
                                     extensions=["py"])
    module = KnowledgeModule(registry=server_registry, use_vectors=False)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[require_device] = lambda: {"device_id": "test", "name": "test"}
    app.state.modules = {"knowledge": module}
    app.state.config = {}
    module.get_instance()

    local = KnowledgeService(registry=KnowledgeRegistry(str(tmp_path / "local-registry.json")))
    return {"server": module.service, "server_project": server_project, "local": local,
            "local_project": local_project, "remote": Remote(TestClient(app))}


def test_sync_takes_the_version_that_fits_the_source(machines):
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    generate(server, sp, "docs", "a.py", DOC + "server a", src_sha(sp, "a.py"), 100)
    generate(server, sp, "docs", "b.py", DOC + "server b", src_sha(sp, "b.py"), 100)
    generate(server, sp, "knowledge", "a.py", '{"component": {"name": "a"}}', src_sha(sp, "a.py"), 100)
    generate(local, lp, "docs", "b.py", DOC + "old local b", "old-sha", 500)   # newer, but outdated
    generate(local, lp, "docs", "c.py", DOC + "local c", src_sha(lp, "c.py"), 200)

    preview = sync.sync_with(machines["remote"], local, lp, dry_run=True)
    assert preview["remote_project"] == sp
    assert preview["pull"] == {"docs": 2, "knowledge": 1, "symbols": 0}
    assert preview["push"] == {"docs": 1, "knowledge": 0, "symbols": 0}

    sync.sync_with(machines["remote"], local, lp)
    local_out = local.build_config(lp).output_dir
    assert open(os.path.join(local_out, "docs", "b.md")).read().endswith("server b")
    assert open(os.path.join(local_out, "knowledge", "a.json")).read() == '{"component": {"name": "a"}}'
    server_out = server.build_config(sp).output_dir
    assert open(os.path.join(server_out, "docs", "c.md")).read().endswith("local c")

    # The received files count as up to date for a later build, and are registered as sources.
    from ai.modules.knowledge.builder import KnowledgeBuilder
    assert KnowledgeBuilder(local.build_config(lp)).file_status("docs", "b.py") == "ok"
    assert {s.id for s in local.registry.sources(lp)} >= {"proj-docs", "proj-knowledge"}
    assert any(s.id == "proj-docs" for s in server.registry.sources(sp))

    again = sync.sync_with(machines["remote"], local, lp, dry_run=True)
    assert sum(again["pull"].values()) == 0 and sum(again["push"].values()) == 0


def test_a_new_project_adopts_the_servers_build_settings(machines):
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    server.registry.set_build_config(sp, source_root="src", extensions=["py"])
    generate(server, sp, "docs", "a.py", DOC, src_sha(sp, "a.py"), 100)
    report = sync.sync_with(machines["remote"], local, lp, pull=True, push=False)
    assert report["pull"]["docs"] == 1
    saved = local.registry.build_config(lp)
    assert saved["source_root"] == "src" and saved["extensions"] == ["py"]


def test_pull_only_needs_a_matching_project(machines):
    local, tmp = machines["local"], os.path.dirname(os.path.dirname(machines["local_project"]))
    other = make_project(__import__("pathlib").Path(tmp) / "other", {"x.py": "x\n"})
    with pytest.raises(sync.SyncError, match="no knowledge for 'other'"):
        sync.sync_with(machines["remote"], local, other, push=False)


def test_a_server_without_the_sources_keeps_everything(machines, tmp_path):
    local, lp = machines["local"], machines["local_project"]
    generate(local, lp, "docs", "a.py", DOC, src_sha(lp, "a.py"), 100)
    missing = str(tmp_path / "nowhere" / "proj")
    report = sync.sync_with(machines["remote"], local, lp, pull=False, remote_project=missing)
    assert report["push"]["docs"] == 1
    out = machines["server"].build_config(missing).output_dir
    assert os.path.isfile(os.path.join(out, "docs", "a.md"))


def test_knowledge_of_moved_sources_is_removed_on_both_sides(machines, tmp_path):
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    for svc, proj in ((server, sp), (local, lp)):
        generate(svc, proj, "docs", "a.py", DOC + "a", src_sha(proj, "a.py"), 100)
        generate(svc, proj, "docs", "b.py", DOC + "b", src_sha(proj, "b.py"), 100)
    # b.py moves to pkg/b.py here; on the server it is gone too
    os.makedirs(os.path.join(lp, "src", "pkg"))
    os.rename(os.path.join(lp, "src", "b.py"), os.path.join(lp, "src", "pkg", "b.py"))
    os.remove(os.path.join(sp, "src", "b.py"))

    preview = sync.sync_with(machines["remote"], local, lp, dry_run=True)
    assert preview["removed_here"] == 1 and preview["removed_there"]["docs"] == 1
    local_out, server_out = local.build_config(lp).output_dir, server.build_config(sp).output_dir
    assert os.path.isfile(os.path.join(local_out, "docs", "b.md"))       # dry run keeps it

    sync.sync_with(machines["remote"], local, lp)
    assert not os.path.exists(os.path.join(local_out, "docs", "b.md"))
    assert not os.path.exists(os.path.join(server_out, "docs", "b.md"))
    assert os.path.isfile(os.path.join(server_out, "docs", "a.md"))
    state = json.load(open(os.path.join(server_out, "docs", ".state.json")))["files"]
    assert "b.py" not in state and "a.py" in state


def test_a_source_still_on_the_server_keeps_its_knowledge_there(machines):
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    generate(server, sp, "docs", "c.py", DOC + "c", src_sha(sp, "c.py"), 100)
    os.remove(os.path.join(lp, "src", "c.py"))          # e.g. another branch here
    report = sync.sync_with(machines["remote"], local, lp, push=True, pull=False)
    assert report["removed_there"]["docs"] == 0
    assert os.path.isfile(os.path.join(server.build_config(sp).output_dir, "docs", "c.md"))


def test_a_server_without_sources_loses_knowledge_deleted_here(machines, tmp_path):
    local, lp = machines["local"], machines["local_project"]
    missing = str(tmp_path / "nowhere" / "proj")
    generate(local, lp, "docs", "a.py", DOC, src_sha(lp, "a.py"), 100)
    generate(local, lp, "docs", "b.py", DOC, src_sha(lp, "b.py"), 100)
    sync.sync_with(machines["remote"], local, lp, pull=False, remote_project=missing)
    out = machines["server"].build_config(missing).output_dir
    assert os.path.isfile(os.path.join(out, "docs", "b.md"))
    os.remove(os.path.join(lp, "src", "b.py"))
    report = sync.sync_with(machines["remote"], local, lp, pull=False, remote_project=missing)
    assert report["removed_here"] == 1 and report["removed_there"]["docs"] == 1
    assert not os.path.exists(os.path.join(out, "docs", "b.md"))


def test_write_refuses_paths_outside_the_kind_folder(machines):
    client = machines["remote"].client
    for target in ["../../evil.md", "/etc/passwd", "docs/../../x.md", ".state.json"]:
        r = client.post("/api/v1/knowledge/sync/write", json={
            "project": machines["server_project"], "kind": "docs",
            "files": [{"rel": "a.py", "target": target, "sha": "s", "at": 1, "content": "x"}]})
        assert r.status_code == 400, target
    r = client.get("/api/v1/knowledge/sync/state", params={"project": "relative/path"})
    assert r.status_code == 400


@pytest.mark.parametrize("incoming,mine,src,has,expected", [
    ({"sha": "new", "at": 1}, None, "new", True, True),            # nothing here
    ({"sha": "x", "at": 1}, None, None, True, False),              # source gone here
    ({"sha": "x", "at": 1}, None, None, False, True),              # no source tree: keep it
    ({"sha": "cur", "at": 1}, {"sha": "old", "at": 9}, "cur", True, True),   # fits the source
    ({"sha": "old", "at": 9}, {"sha": "cur", "at": 1}, "cur", True, False),  # mine fits
    ({"sha": "a", "at": 9}, {"sha": "b", "at": 1}, "c", True, True),         # neither: newer wins
    ({"sha": "a", "at": 1}, {"sha": "b", "at": 9}, "c", True, False),
    ({"sha": "same", "at": 9}, {"sha": "same", "at": 1}, "same", True, False),
])
def test_should_take(incoming, mine, src, has, expected):
    assert sync.should_take(incoming, mine, src, has) is expected


@pytest.mark.parametrize("url,expected", [
    ("git@github.com:me/repo.git", "github.com/me/repo"),
    ("https://github.com/me/repo", "github.com/me/repo"),
    ("https://user@GitHub.com/me/repo.git/", "github.com/me/repo"),
    ("ssh://git@github.com:22/me/repo.git", "github.com/me/repo"),
    ("", None),
])
def test_normalize_remote(url, expected):
    assert sync.normalize_remote(url) == expected


def test_match_project():
    local = {"project": "/home/a/proj", "name": "proj", "git_remote": "github.com/me/proj"}
    by_remote = [{"project": "/srv/x", "name": "x", "git_remote": "github.com/me/proj"},
                 {"project": "/srv/proj", "name": "proj", "git_remote": None}]
    assert sync.match_project(local, by_remote)["project"] == "/srv/x"
    by_name = [{"project": "/srv/proj", "name": "proj", "git_remote": None}]
    assert sync.match_project(local, by_name)["project"] == "/srv/proj"
    two = by_name + [{"project": "/opt/proj", "name": "proj", "git_remote": None}]
    with pytest.raises(sync.SyncError, match="--remote-project"):
        sync.match_project(local, two)


# --- the CLI's client for another server --------------------------------------------------

class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


class FakeServer:
    """Answers pairing with code 123456 and accepts only the token it issued last."""

    def __init__(self):
        self.token, self.calls = None, []

    def __call__(self, method, url, headers=None, timeout=None, json=None, **kwargs):
        path = url.split("://", 1)[1].split("/", 1)[1]
        self.calls.append(path)
        if path == "api/v1/auth/pair/start":
            return FakeResponse(200, {"pairing_id": "p1", "expires_in": 120})
        if path == "api/v1/auth/pair/finish":
            if json["code"] != "123456":
                return FakeResponse(401, {"detail": "Wrong code."})
            self.token = f"tok{len(self.calls)}"
            return FakeResponse(200, {"token": self.token})
        if (headers or {}).get("Authorization") != f"Bearer {self.token}":
            return FakeResponse(401, {"detail": "Unknown or revoked device. Pair again."})
        return FakeResponse(200, {"ok": True})


def test_remote_server_pairs_once_and_keeps_the_token(tmp_path):
    server, codes = FakeServer(), iter(["000000", "123 456"])
    tokens = TokenStore(str(tmp_path / "srv" / "remote_tokens.json"))
    remote = RemoteServer("server-x", tokens=tokens, ask=lambda prompt: next(codes), request=server)
    assert remote.url == "http://server-x:9999"
    assert remote.call("GET", "/api/v1/knowledge/sync/projects") == {"ok": True}
    assert tokens.get("http://server-x:9999") == server.token

    again = RemoteServer("http://server-x:9999/", tokens=tokens, ask=lambda prompt: pytest.fail("asked again"),
                         request=server)
    assert again.call("GET", "/x") == {"ok": True}
    assert_private_mode(tokens.path)


def test_remote_server_pairs_again_when_the_token_is_refused(tmp_path):
    server = FakeServer()
    tokens = TokenStore(str(tmp_path / "t.json"))
    tokens.set("http://server-x:9999", "revoked")
    remote = RemoteServer("server-x:9999", tokens=tokens, ask=lambda prompt: "123456", request=server)
    assert remote.call("GET", "/x") == {"ok": True}
    assert tokens.get("http://server-x:9999") == server.token


@pytest.mark.parametrize("address,expected", [
    ("server-x:9999", "http://server-x:9999"), ("server-x", "http://server-x:9999"),
    ("https://brain.example:8443/", "https://brain.example:8443"), ("192.168.1.183", "http://192.168.1.183:9999"),
])
def test_normalize_url(address, expected):
    assert normalize_url(address) == expected


def test_files_from_builds_without_state_are_synced(machines):
    """Older builds left files without a state entry (or without a sha): a build treats them as up to date."""
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    generate(server, sp, "docs", "a.py", DOC + "tracked", src_sha(sp, "a.py"), 100)
    out = server.build_config(sp).output_dir
    with open(os.path.join(out, "docs", "b.md"), "w") as f:
        f.write(DOC + "legacy b")                          # no state entry at all
    with open(os.path.join(out, "docs", "stray.md"), "w") as f:
        f.write(DOC + "no source")                         # matches no source file: left alone

    report = sync.sync_with(machines["remote"], local, lp, pull=True, push=False)
    assert report["pull"]["docs"] == 2
    local_out = local.build_config(lp).output_dir
    assert open(os.path.join(local_out, "docs", "b.md")).read().endswith("legacy b")
    assert not os.path.exists(os.path.join(local_out, "docs", "stray.md"))
    from ai.modules.knowledge.builder import KnowledgeBuilder
    assert KnowledgeBuilder(local.build_config(lp)).file_status("docs", "b.py") == "ok"


def test_identical_content_is_not_copied(machines):
    server, sp = machines["server"], machines["server_project"]
    local, lp = machines["local"], machines["local_project"]
    generate(server, sp, "docs", "a.py", DOC, "sha-from-server", 100)
    generate(local, lp, "docs", "a.py", DOC, "other-sha", 900)
    report = sync.sync_with(machines["remote"], local, lp, dry_run=True)
    assert report["pull"]["docs"] == 0 and report["push"]["docs"] == 0
