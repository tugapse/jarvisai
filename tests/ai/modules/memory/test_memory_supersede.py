"""Keeping long-term memory current: newer facts supersede the ones they update (phase 1)."""

import time

import pytest

pytest.importorskip("chromadb")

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
