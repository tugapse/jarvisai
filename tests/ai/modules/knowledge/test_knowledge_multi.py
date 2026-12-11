import json
import os

import pytest

from ai.modules.knowledge.multi import MultiProjectKnowledge, project_labels
from ai.modules.knowledge.registry import KnowledgeRegistry
from ai.modules.knowledge.sources import SourceSpec
from ai.modules.knowledge.store import KnowledgeStore


def component(path, summary, nodes=()):
    return {
        "component": {"name": os.path.basename(path).split(".")[0], "source_path": f"/{path}", "type": "service"},
        "vector_memory": {"semantic_summary": summary},
        "graph_nodes": [{"id": f"/{path}#{n}", "label": "Class", "name": n, "signature": ""} for n in nodes],
        "graph_edges": [],
        "metadata": {},
    }


def make_project(root, summary, symbol):
    kn = root / "knowledge"
    kn.mkdir(parents=True)
    # Same relative path in every project: must not shadow each other.
    (kn / "main.json").write_text(json.dumps(component("src/main.py", summary, nodes=[symbol])))
    (root / "src").mkdir()
    (root / "src" / "main.py").write_text("print('hi')\n")
    return SourceSpec(id="knowledge", path=str(kn), kind="knowledge")


@pytest.fixture
def multi(tmp_path):
    stores = {}
    for name, summary, symbol in (("alpha", "Plays music from a playlist queue.", "Player"),
                                  ("beta", "Sends invoices by email every month.", "Invoicer")):
        root = tmp_path / name
        store = KnowledgeStore(background=False)
        store.add_source(make_project(root, summary, symbol))
        stores[name] = (str(root), store)
    return MultiProjectKnowledge(stores)


def test_project_labels_disambiguate_same_folder_name():
    a_web, b_web, c_api = (os.path.normpath(p) for p in ("/a/web", "/b/web", "/c/api"))  # keys are normalized
    labels = project_labels(["/a/web", "/b/web", "/c/api"])
    assert labels[c_api] == "api"
    assert labels[a_web] != labels[b_web]
    assert labels[a_web].startswith("web-")


def test_search_tags_project_and_file(multi, tmp_path):
    hits = multi.search("invoices email")
    assert hits[0]["project"] == "beta"
    assert hits[0]["path"] == "beta:src/main.py"
    assert hits[0]["file"] == os.path.join(str(tmp_path / "beta"), "src", "main.py")


def test_search_filtered_by_project(multi):
    assert all(h["project"] == "alpha" for h in multi.search("main", project="alpha"))
    assert multi.search("invoices", project="nope") == []


def test_same_path_in_two_projects(multi):
    card = multi.get_component("src/main.py")
    assert card["project"] == "alpha" and card["also_in"] == ["beta"]
    card = multi.get_component("beta:src/main.py")
    assert card["project"] == "beta" and "Invoicer" in [s["name"] for s in card["symbols"]]
    assert multi.get_component("src/main.py", project="beta")["project"] == "beta"


def test_find_symbol_across_projects(multi):
    matches = multi.find_symbol("Player")
    assert [m["project"] for m in matches] == ["alpha"]


def test_tools(multi):
    tools = multi.tools.get_tools()
    assert set(tools) == {"list_projects", "search_knowledge", "get_component", "knowledge_neighbors",
                          "find_symbol", "read_doc"}
    assert [p["project"] for p in tools["list_projects"]()["projects"]] == ["alpha", "beta"]
    res = tools["search_knowledge"](query="music playlist")
    assert res["status"] == "SUCCESS" and res["results"][0]["project"] == "alpha"
    bad = tools["search_knowledge"](query="x", project="gamma")
    assert bad["status"] == "FAILED" and bad["projects"] == ["alpha", "beta"]
    assert tools["get_component"](path="beta:src/main.py")["project"] == "beta"


def test_from_registry(tmp_path, monkeypatch):
    registry = KnowledgeRegistry(path=str(tmp_path / "projects.json"))
    for name in ("alpha", "beta"):
        root = tmp_path / name
        registry.add_sources(str(root), [make_project(root, f"{name} summary", "X")])
    kb = MultiProjectKnowledge.from_registry(registry=registry)
    assert sorted(kb.stores) == ["alpha", "beta"]
    assert kb.has_sources()
