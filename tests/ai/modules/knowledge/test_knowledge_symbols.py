"""Symbol references (extract-symbols output) in the KnowledgeStore."""
import json

import pytest

from ai.modules.knowledge.schema import looks_like_symbols, parse_symbols
from ai.modules.knowledge.sources import SourceSpec
from ai.modules.knowledge.store import KnowledgeStore, first_sentence


def component(path, summary, edges=()):
    return {
        "component": {"name": path.rsplit("/", 1)[-1].split(".")[0], "source_path": f"/{path}", "type": "service"},
        "vector_memory": {"semantic_summary": summary},
        "graph_edges": [{"source": f"/{path}", "target": f"/{t}", "relation": "imports"} for t in edges],
    }


def symbols(path, *entries):
    return {"source_path": f"/{path}", "symbols": list(entries)}


ENRICH = {
    "id": "/ai/agents/context_enricher.py#ContextEnricher.enrich", "label": "Method",
    "name": "ContextEnricher.enrich", "parent": "ContextEnricher",
    "signature": "def enrich(self, payload, agent, task) -> dict",
    "description": "Injects relevant components and long-term memories into the agent payload. Results are cached per task.",
    "params": {"payload": "the agent payload, changed in place"},
    "returns": "the payload",
    "calls": ["KnowledgeStore.search"],
}
CLASS = {"name": "ContextEnricher", "label": "Class", "signature": "class ContextEnricher:",
         "description": "Service that adds project knowledge to agent payloads."}
HELPER = {"name": "slugify", "label": "Function", "signature": "def slugify(text) -> str",
          "description": "Turns a title into a lowercase dashed identifier for file names."}


@pytest.fixture
def store(tmp_path):
    kn = tmp_path / "knowledge" / "ai" / "agents"
    kn.mkdir(parents=True)
    (kn / "context_enricher.json").write_text(json.dumps(component(
        "ai/agents/context_enricher.py", "Adds context to agents.", edges=["ai/utils/text.py"])))
    sy = tmp_path / "symbols" / "ai"
    (sy / "agents").mkdir(parents=True)
    (sy / "utils").mkdir(parents=True)
    (sy / "agents" / "context_enricher.json").write_text(json.dumps(
        symbols("ai/agents/context_enricher.py", CLASS, ENRICH, dict(ENRICH))))   # duplicate entry dropped
    # a file with symbols but no component JSON
    (sy / "utils" / "text.json").write_text(json.dumps(symbols("ai/utils/text.py", HELPER)))
    (sy / "utils" / "stray.json").write_text(json.dumps(component("ai/utils/stray.py", "not symbols")))
    s = KnowledgeStore()
    s.add_source(SourceSpec(id="code", path=str(tmp_path / "knowledge"), kind="knowledge"))
    s.add_source(SourceSpec(id="syms", path=str(tmp_path / "symbols"), kind="symbols"))
    return s


class TestSchema:
    def test_looks_like_and_parse(self):
        doc = symbols("a.py", HELPER)
        assert looks_like_symbols(doc) and not looks_like_symbols(component("a.py", "s"))
        assert parse_symbols(doc).symbols[0].description.startswith("Turns")
        with pytest.raises(Exception):
            parse_symbols({"source_path": "/a.py", "symbols": [{"name": " "}]})

    def test_near_types_are_kept(self):
        sym = parse_symbols({"source_path": "/a.py", "symbols": [{
            "name": "f", "returns": None, "raises": "ValueError when empty", "calls": None,
            "params": ["path: the file", {"name": "limit", "description": "max results"}],
            "description": ["Does one thing.", "Then another."], "side_effects": {"fs": "writes"}}]}).symbols[0]
        assert sym.returns == "" and sym.raises == ["ValueError when empty"] and sym.calls == []
        assert sym.params == {"path": "the file", "limit": "max results"}
        assert sym.description == "Does one thing. Then another." and sym.side_effects == '{"fs": "writes"}'

    def test_first_sentence(self):
        assert first_sentence("One thing. Two things.") == "One thing."
        assert first_sentence("x" * 300, 20) == "x" * 17 + "..."


class TestStore:
    def test_loading_counts_and_errors(self, store):
        syms = next(s for s in store.list_sources() if s["id"] == "syms")
        assert syms["symbols"] == 3 and syms["errors"] == 1   # stray component JSON in a symbols source
        assert store.stats()["symbols"] == 3

    def test_component_card_lists_described_symbols(self, store):
        card = store.get_component("ai/agents/context_enricher.py")
        by_name = {s["name"]: s for s in card["symbols"]}
        assert set(by_name) == {"ContextEnricher", "ContextEnricher.enrich"}
        assert by_name["ContextEnricher.enrich"]["description"] == \
            "Injects relevant components and long-term memories into the agent payload."
        assert by_name["ContextEnricher.enrich"]["kind"] == "Method"

    def test_find_symbol_explains_it(self, store):
        hit = store.find_symbol("enrich")[0]
        assert hit["symbol"] == "ContextEnricher.enrich" and hit["path"] == "ai/agents/context_enricher.py"
        assert hit["params"] == {"payload": "the agent payload, changed in place"}
        assert hit["calls"] == ["KnowledgeStore.search"] and hit["returns"] == "the payload"
        assert "raises" not in hit   # empty fields are left out

    def test_file_without_component(self, store):
        hit = store.find_symbol("slugify")[0]
        assert hit["path"] == "ai/utils/text.py" and hit["description"].startswith("Turns a title")
        assert store.find_symbol("slugify", sources=["code"]) == []

    def test_search_finds_the_method(self, store):
        res = store.search("long-term memories cached per task")
        assert res[0]["path"] == "ai/agents/context_enricher.py"
        assert res[0]["symbols"][0]["name"] == "ContextEnricher.enrich"
        other = store.search("dashed identifier for file names")
        assert other[0]["path"] == "ai/utils/text.py" and other[0]["kind"] == "file"

    def test_ingest_symbols(self, store):
        res = store.ingest_documents("fed", [symbols("ai/agents/context_enricher.py", HELPER)])
        assert res["symbols"] == 1 and res["errors"] == 0
