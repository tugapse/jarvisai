"""Keeping long-term memory current, phase 3: consolidation, reflection without repeats, management."""

import time
from types import SimpleNamespace

import pytest

from optional_deps import require

require("chromadb")

import ai.modules.vector_memory.vector_memory as vm
from ai.cli import memory as memory_cli

from tests.ai.modules.memory.test_memory_supersede import MYSQL, POSTGRES, WordEmbedder, contents

TABS = "The user prefers tabs"
SPACES = "The user prefers spaces"


class Consolidator:
    """Stands in for the LLM: consolidate_group answers with fixed statements and records the groups."""

    def __init__(self, answer):
        self.answer = answer
        self.groups = []

    def consolidate_group(self, entries):
        self.groups.append(entries)
        return self.answer(entries) if callable(self.answer) else list(self.answer)

    def judge_relations(self, new, existing):
        return [vm.RELATION_UNRELATED] * len(existing)


@pytest.fixture
def memory(tmp_path, monkeypatch):
    monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: WordEmbedder())
    return vm.VectorMemory("s", db_path=str(tmp_path / "db"), scope_key="project:/repo")


def add_at(memory, text, kind, days_ago):
    memory_id = memory.add_memory(text, source="AGENT", memory_type=kind)
    meta = memory.db.get(ids=[memory_id])[memory_id]
    then = time.time() - days_ago * 86400
    memory.db.update_metadata([memory_id], [{**meta, "created_at": then, "last_accessed_at": time.time()}])
    return memory_id


def status(memory, memory_id):
    return memory.db.get(ids=[memory_id])[memory_id]["status"]


class TestConflictGroups:
    def test_similar_memories_form_a_group_oldest_first(self, memory):
        old = add_at(memory, POSTGRES, "decision", 10)
        new = add_at(memory, MYSQL, "fact", 1)
        add_at(memory, TABS, "user_preference", 5)
        groups = memory.conflict_groups()
        assert [[r["id"] for r in g] for g in groups] == [[old, new]]

    def test_inactive_and_automatic_memories_are_left_out(self, memory):
        add_at(memory, POSTGRES, "decision", 10)
        memory.forget([add_at(memory, MYSQL, "decision", 1)])
        add_at(memory, "The web app uses the mysql database now", "episode", 1)   # not a consolidated kind
        assert memory.conflict_groups() == []


class TestConsolidate:
    def test_the_kept_statement_supersedes_the_rest(self, memory):
        old = add_at(memory, POSTGRES, "decision", 10)
        new = add_at(memory, MYSQL, "decision", 1)
        memory.llm = Consolidator([("decision", MYSQL)])
        report = memory.consolidate()
        assert report["groups"] == 1 and report["changed"] == 1 and report["stored"] == 0 and report["superseded"] == 1
        assert status(memory, old) == vm.STATUS_SUPERSEDED and status(memory, new) == vm.STATUS_ACTIVE
        assert memory.db.get(ids=[old])[old]["superseded_by"] == new
        entries = memory.llm.groups[0]
        assert [e["content"] for e in entries] == [POSTGRES, MYSQL] and entries[0]["date"]  # oldest first, dated
        assert contents(memory.search("web app database")) == [MYSQL]

    def test_a_merged_statement_replaces_the_group(self, memory):
        a = add_at(memory, POSTGRES, "decision", 10)
        b = add_at(memory, MYSQL, "reflection", 1)
        merged = "The web app uses the mysql database since the migration"
        memory.llm = Consolidator([("bogus", merged)])
        report = memory.consolidate()
        assert report["stored"] == 1 and report["superseded"] == 2
        assert status(memory, a) == status(memory, b) == vm.STATUS_SUPERSEDED
        new = [r for r in memory.list_memories() if r["content"] == merged]
        assert new and new[0]["type"] == "decision" and new[0]["source"] == "CONSOLIDATION"  # the user's kind wins
        assert report["details"][0]["after"] == [f"[bogus] {merged}"]

    def test_unchanged_groups_and_unusable_answers_change_nothing(self, memory):
        a = add_at(memory, POSTGRES, "fact", 10)
        b = add_at(memory, MYSQL, "fact", 1)
        for answer in ([("fact", POSTGRES), ("fact", MYSQL)],   # both still hold
                       [],                                      # no answer
                       [("fact", "x"), ("fact", "y"), ("fact", "z")]):   # more statements than memories
            memory.llm = Consolidator(answer)
            assert memory.consolidate()["changed"] == 0
        assert status(memory, a) == status(memory, b) == vm.STATUS_ACTIVE

    def test_dry_run_shows_but_changes_nothing(self, memory):
        a = add_at(memory, POSTGRES, "decision", 10)
        memory.llm = Consolidator([("decision", MYSQL)])
        add_at(memory, MYSQL, "decision", 1)
        report = memory.consolidate(dry_run=True)
        assert report["changed"] == 1 and report["superseded"] == 0
        assert status(memory, a) == vm.STATUS_ACTIVE

    def test_needs_a_model(self, memory):
        memory.llm = None
        with pytest.raises(RuntimeError):
            memory.consolidate()

    def test_llm_answer_parsing(self):
        llm = vm.LLMProvider.__new__(vm.LLMProvider)
        llm.send_raw_request = lambda *a, **k: ("Here you go:\n- decision: Use mysql\n2. **fact**: Port is 5432\n"
                                                "nonsense line\nreflection:   \n")
        assert llm.consolidate_group([{"kind": "fact", "date": "2026-01-01", "content": "x"}]) == [
            ("decision", "Use mysql"), ("fact", "Port is 5432")]


class TestReflection:
    def test_insights_that_repeat_memories_are_not_stored(self, memory):
        memory.remember(POSTGRES, kind="decision")
        for i in range(5):
            memory.add_memory(f"The user prefers tabs {i}", "SELF_TURN", "chat_turn")
        memory.llm = Consolidator([])
        memory.llm.summarize_and_reflect = lambda recent: [POSTGRES, "Spaces were never discussed"]
        assert memory.trigger_reflection() == 1
        assert sum(1 for r in memory.list_memories() if r["content"] == POSTGRES) == 1

    def test_a_reflection_never_supersedes_a_user_fact(self, memory):
        fact = memory.remember(POSTGRES, kind="fact")["id"]
        memory.llm = SimpleNamespace(judge_relations=lambda new, existing: [vm.RELATION_UPDATES] * len(existing))
        result = memory.remember(MYSQL, kind="reflection", source="SELF_REFLECTION", may_supersede=False)
        assert result["stored"] and result["superseded"] == []
        assert status(memory, fact) == vm.STATUS_ACTIVE


class TestManagement:
    def test_list_get_forget_restore(self, memory):
        a = add_at(memory, POSTGRES, "decision", 3)
        b = add_at(memory, TABS, "user_preference", 1)
        assert [r["id"] for r in memory.list_memories()] == [b, a]   # newest first
        assert [r["id"] for r in memory.list_memories(kinds=["decision"])] == [a]

        done, unknown = memory.forget([vm.short_id(a), "m-nothere"])
        assert done == [a] and unknown == ["m-nothere"]
        assert [r["id"] for r in memory.list_memories()] == [b]
        assert POSTGRES not in contents(memory.search("web app database"))
        assert memory.get_memory(vm.short_id(a))["status"] == vm.STATUS_FORGOTTEN
        assert {r["id"]: r["status"] for r in memory.list_memories(include_inactive=True)}[a] == vm.STATUS_FORGOTTEN

        memory.restore([a])
        assert memory.get_memory(a)["status"] == vm.STATUS_ACTIVE
        assert POSTGRES in contents(memory.search("web app database"))

    def test_forget_delete_removes(self, memory):
        a = add_at(memory, POSTGRES, "decision", 3)
        memory.forget([a], delete=True)
        assert memory.get_memory(a) is None and memory.db.count() == 0

    def test_forgotten_fact_said_again_is_stored(self, memory):
        first = memory.remember(POSTGRES, kind="fact")["id"]
        memory.forget([first])
        assert memory.remember(POSTGRES, kind="fact")["stored"]


def cli_args(action, **kw):
    base = {k: v for k, v in memory_cli.DEFAULTS.items()}
    base.update(memory_action=action, **kw)
    return SimpleNamespace(**base)


class TestCli:
    def run(self, memory, action, **kw):
        lines = []
        code = memory_cli.run_action(memory, cli_args(action, **kw), lines.append)
        return code, "\n".join(lines)

    def test_list_search_show(self, memory):
        a = add_at(memory, POSTGRES, "decision", 3)
        code, text = self.run(memory, "list")
        assert code == 0 and vm.short_id(a) in text and "decision" in text and POSTGRES in text
        code, text = self.run(memory, "search", memory_query=["web", "database"])
        assert code == 0 and POSTGRES in text
        code, text = self.run(memory, "show", memory_refs=[vm.short_id(a)])
        assert code == 0 and a in text and "active" in text
        assert self.run(memory, "show", memory_refs=["m-nothere"])[0] == 1

    def test_forget_restore_conflicts_consolidate(self, memory):
        a = add_at(memory, POSTGRES, "decision", 3)
        b = add_at(memory, MYSQL, "decision", 1)
        code, text = self.run(memory, "conflicts")
        assert code == 0 and "1." in text and vm.short_id(a) in text and vm.short_id(b) in text
        memory.llm = Consolidator([("decision", MYSQL)])
        code, text = self.run(memory, "consolidate", memory_dry_run=True)
        assert code == 0 and "Dry run" in text and status(memory, a) == vm.STATUS_ACTIVE
        code, text = self.run(memory, "consolidate")
        assert code == 0 and "1 marked out of date" in text and status(memory, a) == vm.STATUS_SUPERSEDED
        code, text = self.run(memory, "restore", memory_refs=[vm.short_id(a)])
        assert code == 0 and "Restored" in text and status(memory, a) == vm.STATUS_ACTIVE
        code, text = self.run(memory, "forget", memory_refs=[f"{vm.short_id(a)},{vm.short_id(b)}"])
        assert code == 0 and status(memory, b) == vm.STATUS_FORGOTTEN
        assert self.run(memory, "forget", memory_refs=["m-nothere"])[0] == 1

    def test_parser(self):
        from ai.cli import parse_args
        _, args = parse_args(["memory", "forget", "m-1", "m-2", "--delete"], warn=False)
        assert args.memory_action == "forget" and args.memory_refs == ["m-1", "m-2"] and args.memory_delete
        _, args = parse_args(["memory", "list"], warn=False)
        assert args.memory_action == "list" and args.memory_all is False


class TestChatCommand:
    def test_memory_command(self, memory):
        from ai.agents.chat_ui.commands import COMMANDS
        a = add_at(memory, POSTGRES, "decision", 3)
        written = []
        app = SimpleNamespace(orchestrator=SimpleNamespace(vector_memory=memory), write=written.append)
        handler = COMMANDS["/memory"].handler
        handler(app, "")
        assert POSTGRES in written[0] and "/memory search" in written[1]
        handler(app, f"forget {vm.short_id(a)}")
        assert "Forgotten" in written[-1] and status(memory, a) == vm.STATUS_FORGOTTEN
        handler(app, f"restore {vm.short_id(a)}")
        assert status(memory, a) == vm.STATUS_ACTIVE
        handler(app, "conflicts")
        assert "nothing to consolidate" in written[-1]
        app.orchestrator.vector_memory = None
        handler(app, "")
        assert "disabled" in written[-1]
