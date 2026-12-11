import hashlib

import pytest

from optional_deps import require

require("chromadb")

import ai.modules.vector_memory.vector_memory as vm
from ai.modules.vector_memory.multi_scope import MultiScopeMemory


class FakeEmbedder:
    """Bag-of-words vectors: enough for similarity between short sentences."""
    VOCAB = ["postgres", "database", "music", "playlist", "tabs", "spaces", "deploy", "friday"]

    def _vec(self, text):
        low = text.lower()
        v = [float(low.count(w)) for w in self.VOCAB] + [0.01]
        return v

    def embed(self, text):
        return self._vec(text)

    def embed_many(self, texts):
        return [self._vec(t) for t in texts]


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: FakeEmbedder())
    path = str(tmp_path / "db")
    alpha, beta = str(tmp_path / "alpha"), str(tmp_path / "beta")
    vm.VectorMemory("s", db_path=path, scope_key=f"project:{alpha}").add_memory(
        "Alpha uses postgres as its database", "AGENT", "decision")
    vm.VectorMemory("s", db_path=path, scope_key=f"project:{beta}").add_memory(
        "Beta plays music from a playlist", "AGENT", "fact")
    vm.VectorMemory("s", db_path=path, scope_key="global").add_memory(
        "User prefers spaces over tabs", "AGENT", "user_preference")
    vm.VectorMemory("s", db_path=path, scope_key="session:abc").add_memory(
        "Session only postgres note", "AGENT", "fact")
    # A collection from before scope keys were stored in the metadata: matched by its hash.
    legacy = vm.get_chroma_client(path).get_or_create_collection(
        vm.scope_collection_name(f"project:{tmp_path / 'legacy'}"), metadata={"hnsw:space": "cosine"})
    vm.VectorMemory("s", db_path=path, scope_key="x", collection_name=legacy.name).add_memory(
        "Legacy deploys on friday", "AGENT", "fact")
    return path, [alpha, beta, str(tmp_path / "legacy")]


def test_opens_every_scope_but_sessions(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects)
    assert sorted(mem.scopes) == ["alpha", "beta", "global", "legacy"]


def test_unknown_legacy_collection_is_other(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects[:2])
    assert "other" in mem.scopes


def test_search_merges_and_labels(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects)
    hits = mem.search("which database, postgres?", top_k=3)
    assert hits[0]["project"] == "alpha"
    assert all("Session only" not in h["content"] for h in hits)
    only_beta = mem.search("postgres database", top_k=3, project="beta")
    assert {h["project"] for h in only_beta} == {"beta"}


def test_remember_goes_to_global_or_project(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects)
    tools = mem.tools.get_tools()
    assert set(tools) == {"query_memory", "remember"}
    assert tools["remember"](fact="Deploy on friday is forbidden", kind="decision")["saved_in"] == "global"
    assert tools["remember"](fact="Beta playlist has a limit", project="beta")["saved_in"] == "beta"
    assert tools["remember"](fact="x", project="gamma")["status"] == "FAILED"
    # It lands in the real project scope, which a normal agent in that folder opens.
    beta = vm.VectorMemory("s", db_path=path, scope_key=f"project:{projects[1]}")
    assert any("limit" in h["content"] for h in beta.search("playlist", top_k=5))


def test_automatic_memories_are_not_kept(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects)
    assert mem.add_memory("Task: something", "EPISODE_s", "episode") is None
    assert mem.trigger_reflection() == 0


def test_query_memory_output(db):
    path, projects = db
    mem = MultiScopeMemory(db_path=path, project_paths=projects)
    res = mem.tools.get_tools()["query_memory"](query="spaces or tabs")
    assert res["status"] == "SUCCESS"
    assert res["results"][0].startswith("[global][user_preference · ")


def test_new_collections_store_scope_key(db):
    path, _ = db
    names = {c.name: (c.metadata or {}) for c in vm.get_chroma_client(path).list_collections()}
    assert names[vm.scope_collection_name("global")]["scope_key"] == "global"
