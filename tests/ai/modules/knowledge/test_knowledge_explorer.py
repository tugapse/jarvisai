"""KnowledgeExplorer: direct lookups over every project's knowledge, with numbered results."""
import json
import os

import pytest

from ai.modules.knowledge.explorer import KnowledgeExplorer
from ai.modules.knowledge.multi import MultiProjectKnowledge
from ai.modules.knowledge.registry import KnowledgeRegistry
from ai.modules.knowledge.sources import SourceSpec
from ai.modules.knowledge.store import KnowledgeStore


def component(path, summary, nodes=(), edges=()):
    return {
        "component": {"name": os.path.basename(path).split(".")[0], "source_path": f"/{path}", "type": "service"},
        "vector_memory": {"semantic_summary": summary},
        "graph_nodes": [{"id": f"/{path}#{n}", "label": "Class", "name": n, "signature": f"class {n}:"} for n in nodes],
        "graph_edges": [{"source": f"/{path}", "target": f"/{t}", "relation": "imports"} for t in edges],
        "metadata": {},
    }


def make_project(root, summary, symbol):
    kn = root / "knowledge"
    kn.mkdir(parents=True)
    (kn / "main.json").write_text(json.dumps(component("src/main.py", summary, nodes=[symbol], edges=["src/util.py"])))
    (kn / "util.json").write_text(json.dumps(component("src/util.py", "Small helpers.")))
    return SourceSpec(id="knowledge", path=str(kn), kind="knowledge")


@pytest.fixture
def explorer(tmp_path):
    stores = {}
    for name, summary, symbol in (("alpha", "Plays music from a playlist queue.", "Player"),
                                  ("beta", "Sends invoices by email every month.", "Invoicer")):
        store = KnowledgeStore(background=False)
        store.add_source(make_project(tmp_path / name, summary, symbol))
        stores[name] = (str(tmp_path / name), store)
    return KnowledgeExplorer(MultiProjectKnowledge(stores), top_k=5)


def test_search_keeps_numbered_results(explorer):
    hits = explorer.search("invoices email")
    assert hits[0]["path"] == "beta:src/main.py"
    assert explorer.resolve("1") == "beta:src/main.py"
    assert explorer.resolve("#1") == "beta:src/main.py"
    assert explorer.resolve("99") == "99"          # not a result: taken as a path
    assert explorer.resolve("src/main.py") == "src/main.py"


def test_lookups_accept_result_numbers(explorer):
    explorer.search("invoices email")
    card = explorer.show("1")
    assert card["project"] == "beta" and [s["name"] for s in card["symbols"]] == ["Invoicer"]
    links = explorer.links("1", "out")
    assert [e["path"] for e in links["uses"]] == ["src/util.py"] and "used_by" not in links
    both = explorer.links("1", "sideways")   # an unknown direction means both
    assert "uses" in both and "used_by" in both


def test_project_scope(explorer):
    assert explorer.set_project("ALPHA") and explorer.project == "alpha"
    assert all(h["project"] == "alpha" for h in explorer.search("main"))
    assert not explorer.set_project("gamma") and explorer.project == "alpha"
    assert explorer.set_project("all") and explorer.project is None


def test_symbol_and_top(explorer):
    assert [m["project"] for m in explorer.symbol("Player")] == ["alpha"]
    assert explorer.symbol("  ") == []
    assert explorer.set_top_k("2") and explorer.top_k == 2
    assert not explorer.set_top_k("0") and not explorer.set_top_k("x")


def test_ask_prompt_carries_the_results(explorer):
    assert explorer.ask_prompt("why?") == "why?"
    explorer.search("invoices email")
    prompt = explorer.ask_prompt("who sends them?")
    assert prompt.startswith("who sends them?")
    assert "- beta:src/main.py: Sends invoices by email every month." in prompt
    assert explorer.ask_prompt("").startswith("invoices email")


def test_from_registry_loads_one_project(tmp_path):
    registry = KnowledgeRegistry(path=str(tmp_path / "projects.json"))
    for name in ("alpha", "beta"):
        registry.add_sources(str(tmp_path / name), [make_project(tmp_path / name, f"{name} summary", "X")])
    assert sorted(MultiProjectKnowledge.from_registry(registry=registry, project="Beta").stores) == ["beta"]
    assert sorted(MultiProjectKnowledge.from_registry(registry=registry, project=str(tmp_path / "alpha")).stores) == ["alpha"]
    assert not MultiProjectKnowledge.from_registry(registry=registry, project="gamma").has_sources()
