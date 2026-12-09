"""Keeping long-term memory current: newer facts supersede the ones they update (phase 1)."""

import json
import time

import pytest

from optional_deps import require

require("chromadb")

import ai.modules.vector_memory.vector_memory as vm
from ai.modules.vector_memory.multi_scope import MultiScopeMemory


class WordEmbedder:
    """Bag-of-words vectors over a small vocabulary (deterministic similarity for short sentences)."""
    VOCAB = ["the", "web", "app", "uses", "database", "postgres", "mysql", "user", "prefers", "tabs", "spaces"]

    def _vec(self, text):
        words = text.lower().replace(".", " ").split()
        return [float(words.count(w)) for w in self.VOCAB] + [0.01]

    def embed(self, text):
        return self._vec(text)

    def embed_many(self, texts):
        return [self._vec(t) for t in texts]


class Judge:
    """Stands in for the LLM: answers judge_relations with a fixed verdict, and records the calls."""

    def __init__(self, verdict):
        self.verdict = verdict
        self.calls = []

    def judge_relations(self, new, existing):
        self.calls.append((new, list(existing)))
        return [self.verdict] * len(existing)


POSTGRES = "The web app uses the postgres database"
MYSQL = "The web app uses the mysql database"


@pytest.fixture
def memory(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: WordEmbedder())
    return vm.VectorMemory("s", db_path=str(tmp_path / "db"), scope_key="project:/repo")


def contents(hits):
    return [h["content"] for h in hits]


class TestRemember:
    def test_update_supersedes_the_old_memory(self, memory):
        first = memory.remember(POSTGRES, kind="decision")
        memory.llm = Judge(vm.RELATION_UPDATES)
        second = memory.remember(MYSQL, kind="decision")
        assert second["stored"] and second["superseded"] == [first["id"]]
        assert contents(memory.search("which database does the web app use")) == [MYSQL]
        both = memory.search("which database does the web app use", include_superseded=True)
        assert set(contents(both)) == {POSTGRES, MYSQL}
        old = memory.db.get(ids=[first["id"]])[first["id"]]
        assert old["status"] == vm.STATUS_SUPERSEDED and old["superseded_by"] == second["id"]
        assert old["superseded_at"] > 0 and old["content"] == POSTGRES   # kept, not deleted

    def test_same_fact_is_not_stored_twice(self, memory):
        first = memory.remember(POSTGRES, kind="decision")
        memory.llm = Judge(vm.RELATION_SAME)
        again = memory.remember("The web app uses the postgres database.", kind="decision")
        assert not again["stored"] and again["duplicate_of"] == first["id"]
        assert memory.db.count() == 1

    def test_unrelated_facts_both_stay(self, memory):
        memory.remember(POSTGRES, kind="decision")
        memory.llm = Judge(vm.RELATION_UNRELATED)
        result = memory.remember(MYSQL, kind="fact")
        assert result["stored"] and result["superseded"] == []
        assert len(memory.search("web app database")) == 2

    def test_llm_is_asked_only_about_similar_memories(self, memory):
        memory.remember("The user prefers spaces", kind="user_preference")
        memory.llm = Judge(vm.RELATION_UPDATES)
        memory.remember(POSTGRES, kind="decision")
        assert memory.llm.calls == []   # nothing similar: no LLM call

    def test_without_llm_only_near_identical_text_is_a_duplicate(self, memory):
        first = memory.remember(POSTGRES, kind="decision")
        assert memory.remember(POSTGRES + ".", kind="decision")["duplicate_of"] == first["id"]
        other = memory.remember(MYSQL, kind="decision")
        assert other["stored"] and other["superseded"] == []

    def test_explicit_replaces_with_short_id(self, memory):
        old = memory.remember("The user prefers tabs", kind="user_preference")
        new = memory.remember("The user prefers spaces", kind="user_preference",
                              replaces=[vm.short_id(old["id"]), "m-nothere"])
        assert new["superseded"] == [old["id"]] and new["unknown"] == ["m-nothere"]
        assert contents(memory.search("user prefers")) == ["The user prefers spaces"]

    def test_automatic_memories_are_not_checked(self, memory):
        memory.llm = Judge(vm.RELATION_UPDATES)
        memory.add_memory(POSTGRES, "SENTINEL", "distilled_observation")
        memory.add_memory(MYSQL, "SENTINEL", "distilled_observation")
        assert memory.llm.calls == [] and len(memory.search("web app database")) == 2


class TestSearch:
    def test_newer_decision_ranks_first_even_if_the_old_one_is_recalled_often(self, memory):
        old = memory.remember(POSTGRES, kind="decision")
        memory.remember(MYSQL, kind="decision")
        meta = memory.db.get(ids=[old["id"]])[old["id"]]
        year_ago = time.time() - 365 * 24 * 3600
        memory.db.update_metadata([old["id"]], [{**meta, "created_at": year_ago, "last_accessed_at": time.time()}])
        hits = memory.search("the web app database")
        assert contents(hits)[0] == MYSQL

    def test_hits_carry_id_and_date(self, memory):
        memory.remember(POSTGRES, kind="decision")
        hit = memory.search("web app database")[0]
        assert hit["id"] and vm.memory_date(hit["created_at"]) == time.strftime("%Y-%m-%d")

    def test_memories_from_before_have_no_status_and_count_as_active(self, memory):
        vector = WordEmbedder().embed(POSTGRES)
        memory.db.upsert("legacy", vector, {"content": POSTGRES, "type": "decision", "created_at": time.time()})
        assert contents(memory.search("web app database")) == [POSTGRES]


class TestTools:
    def test_query_memory_shows_kind_date_and_id(self, memory):
        stored = memory.remember(POSTGRES, kind="decision")
        res = memory.tools.query_memory(query="web app database")
        assert res["results"][0] == f"[decision · {time.strftime('%Y-%m-%d')} · {vm.short_id(stored['id'])}] {POSTGRES}"
        assert "newer one" in res["note"]

    def test_remember_tool_reports_superseded(self, memory):
        old = memory.tools.remember(fact="The user prefers tabs", kind="user_preference")
        res = memory.tools.remember(fact="The user prefers spaces", kind="user_preference", replaces=old["id"])
        assert res["status"] == "SUCCESS" and res["superseded"] == [old["id"]]
        dup = memory.tools.remember(fact="The user prefers spaces", kind="user_preference")
        assert dup["id"] == res["id"] and "Already remembered" in dup["note"]


class TestJudgeParsing:
    def test_relations_are_parsed_per_number(self, monkeypatch):
        provider = vm.LLMProvider(llm=object())
        monkeypatch.setattr(provider, "send_raw_request",
                            lambda payload, system_prompt="": "1: UPDATES\n2. same\n3 - CONTRADICTS\n9: SAME")
        assert provider.judge_relations("new", ["a", "b", "c", "d"]) == ["updates", "same", "updates", "unrelated"]


class TestMultiScope:
    def test_replaces_reaches_another_scope(self, tmp_path, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: WordEmbedder())
        path = str(tmp_path / "db")
        project = str(tmp_path / "webapp")
        old_id = vm.VectorMemory("s", db_path=path, scope_key=f"project:{project}").remember(
            POSTGRES, kind="decision")["id"]
        mem = MultiScopeMemory(db_path=path, project_paths=[project])
        res = mem.tools.get_tools()["remember"](fact="The user prefers spaces", replaces=[vm.short_id(old_id)])
        assert res["saved_in"] == "global" and res["superseded"] == [vm.short_id(old_id)]
        assert POSTGRES not in contents(mem.search("web app database"))


# ---------------------------------------------------------------- phase 2: file staleness and expiry

class TestFileStaleness:
    def _memory_in(self, tmp_path, monkeypatch, root):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: WordEmbedder())
        import ai.tools.base as base
        monkeypatch.setattr(base, "PROJECT_ROOT", str(root))
        return vm.VectorMemory("s", db_path=str(tmp_path / "db"), scope_key="project:/repo")

    def test_memory_about_a_changed_file_is_flagged_and_demoted(self, tmp_path, monkeypatch):
        root = tmp_path / "project"
        (root / "src").mkdir(parents=True)
        db_file = root / "src" / "db.py"
        db_file.write_text("ENGINE = 'postgres'\n")
        memory = self._memory_in(tmp_path, monkeypatch, root)
        memory.add_memory(POSTGRES, "SENTINEL", "distilled_observation", files=["@ROOT/src/db.py"])
        stored = next(iter(memory.db.get().values()))
        assert str(db_file) in json.loads(stored["files"])

        hit = memory.search("web app database")[0]
        assert hit["stale"] == []
        fresh_score = hit["score"]

        db_file.write_text("ENGINE = 'mysql'\n")
        hit = memory.search("web app database")[0]
        assert hit["stale"] == ["db.py"] and hit["score"] < fresh_score - 0.4
        assert memory.search("web app database", skip_stale=True) == []
        res = memory.tools.query_memory(query="web app database")
        assert "may be outdated: db.py changed since" in res["results"][0]

    def test_deleted_file_counts_as_changed(self, tmp_path, monkeypatch):
        root = tmp_path / "project"
        root.mkdir()
        (root / "a.py").write_text("x = 1\n")
        memory = self._memory_in(tmp_path, monkeypatch, root)
        memory.add_memory(POSTGRES, "EPISODE", "episode", files=["a.py", "missing.py"])
        (root / "a.py").unlink()
        assert memory.search("web app database")[0]["stale"] == ["a.py"]

    def test_memories_without_files_are_never_stale(self, memory):
        memory.add_memory(POSTGRES, "SENTINEL", "distilled_observation")
        assert memory.search("web app database", skip_stale=True)[0]["stale"] == []

    def test_result_paths(self):
        from ai.agents.context_sentinel import result_paths
        assert result_paths({"files": {"@ROOT/a.py": "x"}, "line_ranges": {"@ROOT/a.py": [1, 2, 3]}}) == ["@ROOT/a.py"]
        assert result_paths({"results": {"@ROOT/b.py": "y", "count": 2}, "path": "src/c.py"}) == ["@ROOT/b.py", "src/c.py"]
        assert result_paths({"output": "text"}) == [] and result_paths("plain") == []


class TestExpiry:
    def _age(self, memory, memory_id, days):
        meta = memory.db.get(ids=[memory_id])[memory_id]
        then = time.time() - days * 86400
        memory.db.update_metadata([memory_id], [{**meta, "created_at": then, "last_accessed_at": then}])

    def test_unused_automatic_memories_expire_but_decisions_never(self, memory):
        chat = memory.add_memory("The user prefers tabs today", "SELF_TURN", "chat_turn")
        decision = memory.remember(POSTGRES, kind="decision")["id"]
        self._age(memory, chat, 31)
        self._age(memory, decision, 3650)
        assert "The user prefers tabs today" not in contents(memory.search("user prefers tabs"))  # past its lifetime
        assert contents(memory.search("web app database")) == [POSTGRES]  # durable: no lifetime
        assert memory.expire_old() == 1
        meta = memory.db.get(ids=[chat])[chat]
        assert meta["status"] == vm.STATUS_EXPIRED and meta["expired_at"] > 0 and meta["content"]  # kept
        assert memory.expire_old() == 0

    def test_recalled_memories_stay_alive(self, memory):
        chat = memory.add_memory("The user prefers tabs today", "SELF_TURN", "chat_turn")
        self._age(memory, chat, 20)
        memory.search("user prefers tabs")   # recalled now: last_accessed_at refreshed
        meta = memory.db.get(ids=[chat])[chat]
        memory.db.update_metadata([chat], [{**meta, "created_at": time.time() - 40 * 86400}])
        assert memory.expire_old() == 0

    def test_lifetimes_are_configurable(self, tmp_path, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: WordEmbedder())
        memory = vm.VectorMemory("s", db_path=str(tmp_path / "db"), scope_key="global",
                                 expire_days={"chat_turn": 0, "fact": 10, "bad": "x"})
        assert memory.expire_days["chat_turn"] == 0 and memory.expire_days["fact"] == 10
        assert memory.expire_days["episode"] == vm.DEFAULT_EXPIRE_DAYS["episode"] and "bad" not in memory.expire_days
        chat = memory.add_memory("The user prefers tabs today", "SELF_TURN", "chat_turn")
        self._age(memory, chat, 400)
        assert memory.expire_old() == 0   # 0 = forever

    def test_expired_fact_said_again_is_current_again(self, memory):
        first = memory.remember(POSTGRES, kind="fact")["id"]
        meta = memory.db.get(ids=[first])[first]
        memory.db.update_metadata([first], [{**meta, "status": vm.STATUS_EXPIRED}])
        again = memory.remember(POSTGRES, kind="fact")
        assert again["stored"] and memory.db.get(ids=[first])[first]["status"] == vm.STATUS_ACTIVE
