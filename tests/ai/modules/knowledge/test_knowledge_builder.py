import json
import os
import time
from types import SimpleNamespace

import pytest

import ai.modules.knowledge.builder as builder_mod
from ai.modules.knowledge.builder import (
    parse_kinds, pin_source_path,
    KnowledgeBuilder, KnowledgeService, clean_output, resolve_build_config, validate_output,
)
from ai.modules.knowledge.knowledge_module import KnowledgeModule
from ai.modules.knowledge.registry import KnowledgeRegistry, project_slug
from ai.modules.knowledge.sources import SourceSpec
from ai.modules.knowledge.store import KnowledgeStore

MAIN = "from app import util\nfrom app.util import helper\n\ndef main():\n    return helper()\n"
UTIL = "def helper():\n    return 42\n"


class FakeLLM:
    """Answers like the model: Markdown for docs, component JSON for knowledge."""

    def __init__(self, bad_json_times=0):
        self.calls = []
        self.bad_json_times = bad_json_times

    def __call__(self, messages, system_prompt):
        self.calls.append(messages)
        context = messages[3]["content"]
        source = context.split("CURRENT SOURCE: ", 1)[1].split(" |", 1)[0]
        if "SYMBOL REFERENCE" in messages[1]["content"]:
            return json.dumps({"source_path": f"/{source}", "symbols": [
                {"name": "helper", "label": "Function", "signature": "def helper()",
                 "description": "Returns the answer."}]})
        if "CURRENT TARGET:" in context and ".json" in context.split("\n", 1)[0]:
            if self.bad_json_times > 0:
                self.bad_json_times -= 1
                return "Sure! Here is the JSON: {not valid"
            return "```json\n" + json.dumps({
                "component": {"name": os.path.basename(source).split(".")[0], "source_path": f"/{source}",
                              "type": "module"},
                "vector_memory": {"semantic_summary": f"Summary of {source}, which computes helper values."},
                "graph_nodes": [{"id": f"/{source}#helper", "label": "Function", "name": "helper", "signature": "helper()"}],
                "graph_edges": [],
            }) + "\n```"
        return f"## 1. Overview & Purpose\nThe file {source} " + "provides helper logic for the application " * 4


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "main.py").write_text(MAIN)
    (root / "src" / "app" / "util.py").write_text(UTIL)
    (root / "src" / "app" / "notes.txt").write_text("not source")
    (root / "src" / ".hidden").mkdir()
    (root / "src" / ".hidden" / "x.py").write_text("x = 1")
    return root


@pytest.fixture
def registry(tmp_path):
    return KnowledgeRegistry(str(tmp_path / "registry" / "projects.json"))


def make_config(project, tmp_path, **kw):
    kw.setdefault("extensions", ["py"])
    return resolve_build_config(str(project), None, None, output_dir=str(tmp_path / "out"), **kw)


class TestConfig:
    def test_defaults(self, project, registry, tmp_path):
        cfg = resolve_build_config(str(project), registry, {"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb")})
        assert cfg.source_root == str(project / "src")
        assert cfg.extensions == [] and cfg.all_files and cfg.extensions_label == "all text files"
        assert cfg.output_dir == str(tmp_path / "kb" / project_slug(str(project)))
        assert cfg.target_rel("knowledge", "app/main.py") == "app/main.json"

    def test_registry_values_win_over_defaults(self, project, registry, tmp_path):
        registry.set_build_config(str(project), source_root=".", extensions=["ts", "js"], output=str(tmp_path / "o"))
        cfg = resolve_build_config(str(project), registry, None)
        assert cfg.source_root == str(project) and cfg.extensions == ["ts", "js"] and cfg.output_dir == str(tmp_path / "o")
        assert resolve_build_config(str(project), registry, None, extensions=[".py, md"]).extensions == ["py", "md"]


class TestAllFiles:
    """No --ext: every text file, without binaries, lockfiles, big or git-ignored files."""

    @pytest.fixture
    def mixed(self, tmp_path):
        import subprocess
        root = tmp_path / "mixed"
        (root / "web").mkdir(parents=True)
        (root / "web" / "card.component.ts").write_text("export class Card {}\n")
        (root / "web" / "card.component.html").write_text("<div>card</div>\n")
        (root / "web" / "app.min.js").write_text("var a=1;")
        (root / "Dockerfile").write_text("FROM python:3.12\n")
        (root / "README.md").write_text("# Mixed\n")
        (root / "package-lock.json").write_text("{}")
        (root / "logo.png").write_bytes(b"\x89PNG\r\n")
        (root / "blob.dat").write_bytes(b"abc\0def")
        (root / "big.txt").write_text("x" * (builder_mod.MAX_FILE_BYTES + 1))
        (root / "gen").mkdir()
        (root / "gen" / "out.py").write_text("x = 1\n")
        (root / "secret.env").write_text("A=1\n")
        (root / ".gitignore").write_text("gen/\n*.env\n")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        return root

    def test_scan_skips_what_should_not_be_documented(self, mixed, tmp_path):
        b = KnowledgeBuilder(resolve_build_config(str(mixed), None, None, output_dir=str(tmp_path / "out")))
        assert b.scan() == ["Dockerfile", "README.md", "web/card.component.html", "web/card.component.ts"]
        assert b.to_rel("logo.png") is None and b.to_rel("README.md") == "README.md"

    def test_same_name_without_extension_keeps_full_name(self, mixed, tmp_path):
        b = KnowledgeBuilder(resolve_build_config(str(mixed), None, None, output_dir=str(tmp_path / "out")))
        b.scan()
        assert b.config.target_rel("docs", "web/card.component.ts") == "web/card.component.ts.md"
        assert b.config.target_rel("docs", "web/card.component.html") == "web/card.component.html.md"
        assert b.config.target_rel("docs", "README.md") == "README.md"

    def test_output_inside_the_project_is_not_scanned(self, mixed):
        (mixed / "kb" / "docs").mkdir(parents=True)
        (mixed / "kb" / "docs" / "README.md").write_text("# doc\n")
        b = KnowledgeBuilder(resolve_build_config(str(mixed), None, None, output_dir=str(mixed / "kb")))
        assert not [f for f in b.scan() if f.startswith("kb/")]

    @pytest.mark.parametrize("value", ["all", "*", ["ALL"], ".py, all"])
    def test_ext_all_resets_saved_extensions(self, project, registry, value):
        registry.set_build_config(str(project), extensions=["py"])
        assert resolve_build_config(str(project), registry, None).extensions == ["py"]
        assert resolve_build_config(str(project), registry, None, extensions=[value] if isinstance(value, str) else value).extensions == []

    def test_saved_all_wins_over_config(self, project, registry):
        registry.set_build_config(str(project), extensions=[])
        assert resolve_build_config(str(project), registry, {"KNOWLEDGE_EXTENSIONS": ["py"]}).extensions == []
        assert resolve_build_config(str(project), None, {"KNOWLEDGE_EXTENSIONS": ["py"]}).extensions == ["py"]
        assert resolve_build_config(str(project), None, {"KNOWLEDGE_EXTENSIONS": ["all"]}).extensions == []


class TestOutputChecks:
    def test_clean_output(self):
        assert clean_output("knowledge", '```json\n{"a": 1}\n```') == '{"a": 1}\n'
        assert clean_output("knowledge", 'Here you go: {"a": 1} hope it helps') == '{"a": 1}\n'
        assert clean_output("docs", "```markdown\n# Doc\ntext\n```") == "# Doc\ntext\n"

    def test_clean_output_repairs_llm_json(self):
        # missing comma, trailing chatter
        assert json.loads(clean_output("symbols", 'Here: {"source_path": "/a.py"\n "symbols": []} ok')) == \
            {"source_path": "/a.py", "symbols": []}
        # cut off before the last closers
        cut = '{"source_path": "/a.py", "symbols": [{"name": "f", "description": "Does it."}'
        assert json.loads(clean_output("symbols", cut))["symbols"][0]["name"] == "f"
        # beyond repair: left as it was, so validation reports it
        assert clean_output("knowledge", '{"a": "open') == '{"a": "open\n'

    def test_validate(self):
        assert validate_output("knowledge", "{bad") .startswith("invalid JSON")
        assert validate_output("knowledge", '{"x": 1}') == "JSON has no 'component' object"
        assert "schema" in validate_output("knowledge", '{"component": {"name": "x"}}')
        assert validate_output("docs", "too short") == "documentation too short"

    def test_validate_symbols(self):
        ok = {"source_path": "/a.py", "symbols": [{"name": "A.run", "label": "Method", "params": {"x": "y"}}]}
        assert validate_output("symbols", json.dumps(ok)) is None
        assert validate_output("symbols", "{bad").startswith("invalid JSON")
        assert "schema" in validate_output("symbols", '{"symbols": []}')
        assert validate_output("symbols", '{"source_path": "/a.py", "symbols": [{"name": ""}]}') == \
            "schema: symbols.0.name: Value error, symbol name is required"
        assert clean_output("symbols", 'Here: {"source_path": "/a.py", "symbols": []} done') == \
            '{"source_path": "/a.py", "symbols": []}\n'

    def test_default_llm_call_keeps_quoted_tokens(self):
        seen = {}

        class Model:
            system_prompt, intercept_tools = "orig", True

            def chat(self, messages, stream=True):
                seen["intercept"] = self.intercept_tools
                yield from ["<think>plan</think>\n", "handles ____@tool, <|im_end|> ", "and <think> tags"]
        llm = Model()
        out = builder_mod.default_llm_call(llm)([], "sys")
        assert out == "handles ____@tool, <|im_end|> and <think> tags" and seen["intercept"] is False
        assert llm.intercept_tools is True and llm.system_prompt == "orig"

    def test_parse_kinds(self):
        assert parse_kinds(None) is None and parse_kinds("") is None
        assert parse_kinds("docs, Knowledge") == ["docs", "knowledge"]
        assert parse_kinds(["symbols", "docs,symbols"]) == ["symbols", "docs"]
        with pytest.raises(ValueError, match="unknown kind 'doc'"):
            parse_kinds("doc")

    def test_pin_source_path(self):
        text = '{"source_path": "src/app/a.py", "symbols": []}'
        assert json.loads(pin_source_path("symbols", text, "app/a.py"))["source_path"] == "/app/a.py"
        same = '{"source_path": "/app/a.py", "symbols": []}'
        assert pin_source_path("symbols", same, "app/a.py") == same
        assert pin_source_path("docs", "# x", "app/a.py") == "# x"


class TestBuilder:
    def test_scan_and_to_rel(self, project, tmp_path):
        b = KnowledgeBuilder(make_config(project, tmp_path))
        assert b.scan() == ["app/main.py", "app/util.py"]
        assert b.to_rel("@ROOT/src/app/main.py") == "app/main.py"
        assert b.to_rel("src/app/util.py") == "app/util.py"
        assert b.to_rel("app/util.py") == "app/util.py"
        assert b.to_rel("src/app/notes.txt") is None
        assert b.to_rel("/etc/passwd") is None

    def test_full_build_mirrors_tree_with_doc_context_and_filtered_manifest(self, project, tmp_path):
        llm = FakeLLM()
        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm)
        report = b.run(mode="missing")
        assert report["done"] == ["app/main.py", "app/util.py"] and not report["failed"]
        out = tmp_path / "out"
        assert (out / "docs" / "app" / "main.md").read_text().startswith("## 1. Overview")
        data = json.loads((out / "knowledge" / "app" / "util.json").read_text())
        assert data["component"]["source_path"] == "/app/util.py"
        # docs first, then knowledge with the doc as context
        main_calls = [c for c in llm.calls if "CURRENT SOURCE: app/main.py" in c[3]["content"]]
        assert ".md" in main_calls[0][3]["content"].split("\n")[0]
        assert "END OF DOCUMENTATION CONTEXT" in main_calls[1][2]["content"]
        # manifest: main refers to util, util refers to nothing else
        assert "[app/util.py -> app/util.md]" in main_calls[0][3]["content"]
        util_call = next(c for c in llm.calls if "CURRENT SOURCE: app/util.py" in c[3]["content"])
        assert "app/main" not in util_call[3]["content"]
        assert b.status()["knowledge"]["ok"] == 2

    def test_changed_mode_uses_source_sha(self, project, tmp_path):
        llm = FakeLLM()
        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm)
        b.run()
        calls = len(llm.calls)
        assert KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm).run()["done"] == []
        assert len(llm.calls) == calls
        (project / "src" / "app" / "util.py").write_text(UTIL + "\n# changed\n")
        b2 = KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm)
        assert b2.status()["docs"]["outdated"] == 1
        assert b2.run()["done"] == ["app/util.py"]
        assert len(llm.calls) == calls + 3   # docs, knowledge, symbols

    def test_invalid_output_is_retried_then_recorded(self, project, tmp_path):
        llm = FakeLLM(bad_json_times=4)  # both files fail twice (first try + retry)
        b = KnowledgeBuilder(make_config(project, tmp_path, kinds=["knowledge"]), llm_call=llm)
        report = b.run()
        assert [f["file"] for f in report["failed"]] == ["app/main.py", "app/util.py"]
        assert "invalid JSON" in report["failed"][0]["error"]
        assert "rejected" in llm.calls[1][-1]["content"]          # the retry tells the model why
        st = b.status()["knowledge"]
        assert st["error"] == 2 and st["error_files"] == ["app/main.py", "app/util.py"]
        # failed files are retried by the next run
        assert KnowledgeBuilder(make_config(project, tmp_path, kinds=["knowledge"]), llm_call=FakeLLM()).run()["done"] == \
            ["app/main.py", "app/util.py"]

    def test_retry_can_succeed(self, project, tmp_path):
        b = KnowledgeBuilder(make_config(project, tmp_path, kinds=["knowledge"]), llm_call=FakeLLM(bad_json_times=1))
        report = b.run(files=["src/app/util.py"])
        assert report["done"] == ["app/util.py"] and not report["failed"]

    def test_max_files_and_explicit_files(self, project, tmp_path):
        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=FakeLLM())
        report = b.run(max_files=1)
        assert report["done"] == ["app/main.py"] and report["remaining"] == 1
        # explicit files are regenerated even when up to date
        llm = FakeLLM()
        b2 = KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm)
        assert b2.run(files=["@ROOT/src/app/main.py", "src/app/notes.txt"])["done"] == ["app/main.py"]
        assert len(llm.calls) == 3   # docs, knowledge, symbols

    def test_too_large_for_context(self, project, tmp_path):
        llm = SimpleNamespace(token_info_count=SimpleNamespace(max_context_window=200, max_output_tokens=100))
        assert builder_mod._context_limit(llm) == 100
        # gguf before loading: token_info_count says 2048, the configured n_ctx wins
        loading = SimpleNamespace(_n_ctx=35000, token_info_count=SimpleNamespace(max_context_window=2048, max_output_tokens=12096))
        assert builder_mod._context_limit(loading) == 35000 - 12096
        b = KnowledgeBuilder(make_config(project, tmp_path), llm=llm, llm_call=FakeLLM())
        report = b.run(files=["src/app/util.py"])
        assert "too large" in report["failed"][0]["error"]

    def test_outputs_of_moved_sources_are_removed(self, project, tmp_path):
        llm = FakeLLM()
        KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm).run()
        out = tmp_path / "out"
        assert (out / "docs" / "app" / "util.md").is_file()
        # app/util.py moves to app/tools/util.py
        (project / "src" / "app" / "tools").mkdir()
        (project / "src" / "app" / "util.py").rename(project / "src" / "app" / "tools" / "util.py")

        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm)
        preview = b.preview()
        assert {(o["kind"], o["file"]) for o in preview["orphans"]} == \
            {("docs", "app/util.md"), ("knowledge", "app/util.json"), ("symbols", "app/util.json")}
        report = b.run()
        assert report["done"] == ["app/tools/util.py"]
        assert len(report["pruned"]) == 3
        for kind, ext in (("docs", ".md"), ("knowledge", ".json"), ("symbols", ".json")):
            assert not (out / kind / "app" / f"util{ext}").exists()
            assert (out / kind / "app" / "tools" / f"util{ext}").is_file()
            assert (out / kind / "app" / f"main{ext}").is_file()
            state = json.loads((out / kind / ".state.json").read_text())["files"]
            assert "app/util.py" not in state and "app/tools/util.py" in state

    def test_prune_removes_empty_folders_and_keeps_other_extensions(self, project, tmp_path):
        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=FakeLLM())
        b.run()
        out = tmp_path / "out"
        # an output of a source with an extension outside this build still has its source
        (out / "docs" / "app" / "notes.md").write_text("kept")
        (project / "src" / "app" / "main.py").unlink()
        (project / "src" / "app" / "util.py").unlink()
        result = KnowledgeBuilder(make_config(project, tmp_path)).prune()
        assert result["count"] == 6
        assert (out / "docs" / "app" / "notes.md").is_file()
        assert not (out / "knowledge" / "app").exists()

    def test_prune_does_nothing_without_the_source_root(self, project, tmp_path):
        KnowledgeBuilder(make_config(project, tmp_path), llm_call=FakeLLM()).run()
        cfg = make_config(project, tmp_path)
        cfg.source_root = str(project / "missing")
        assert KnowledgeBuilder(cfg).prune()["count"] == 0
        assert (tmp_path / "out" / "docs" / "app" / "main.md").is_file()

    def test_cancel(self, project, tmp_path):
        b = KnowledgeBuilder(make_config(project, tmp_path), llm_call=FakeLLM())
        b.cancel_event.set()
        report = b.run()
        assert report["done"] == [] and report["cancelled"] is True


class TestServiceAndRegistry:
    def test_registry_roundtrip(self, registry, project):
        registry.add_sources(str(project), [SourceSpec("a", "/x/a", "docs"), SourceSpec("b", "/x/b")])
        registry.add_sources(str(project), [SourceSpec("a", "/x/a2", "docs")])     # same id: replaced
        assert [(s.id, s.path) for s in registry.sources(str(project))] == [("b", "/x/b"), ("a", "/x/a2")]
        assert registry.remove_source(str(project), "b") and not registry.remove_source(str(project), "b")
        registry.set_build_config(str(project), extensions=["py"])
        assert KnowledgeRegistry(registry.path).build_config(str(project)) == {"extensions": ["py"]}

    def test_build_registers_and_loads_outputs(self, project, registry, tmp_path):
        store = KnowledgeStore()
        service = KnowledgeService(store=store, registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb"),
                                                                       "KNOWLEDGE_EXTENSIONS": ["py"]})
        store.mark_stale(str(project / "src" / "app" / "util.py"))
        report = service.build(str(project), llm_call=FakeLLM())
        assert report["done"] == ["app/main.py", "app/util.py"]
        entry = registry.get(str(project))
        assert entry["build"]["source_root"] == "src" and entry["build"]["extensions"] == ["py"]
        assert {s["id"] for s in entry["sources"]} == {"proj-docs", "proj-knowledge", "proj-symbols"}
        card = store.get_component("app/main.py")
        assert card["summary"].startswith("Summary of app/main.py") and card["doc"]["path"] == "app/main.md"
        assert store.stale_keys() == []      # regenerated knowledge is current again

    def test_export_copies_outputs_into_the_project_and_is_remembered(self, project, registry, tmp_path):
        service = KnowledgeService(store=None, registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb"),
                                                                      "KNOWLEDGE_EXTENSIONS": ["py"]})
        report = service.build(str(project), llm_call=FakeLLM(), export_dir=".agents/knowledge")
        export = project / ".agents" / "knowledge"
        assert report["export"]["path"] == str(export) and report["export"]["copied"] == 6
        assert (export / "docs" / "app" / "main.md").is_file()
        assert (export / "knowledge" / "app" / "util.json").is_file()
        assert (export / "symbols").is_dir()
        assert not list(export.rglob(".state.json"))
        assert registry.get(str(project))["build"]["export"] == ".agents/knowledge"

        # Later builds export without the flag; a file gone from the output goes from the copy too.
        stale = export / "docs" / "app" / "old.md"
        stale.write_text("gone")
        report = service.build(str(project), llm_call=FakeLLM(), files=["app/main.py"], force=True)
        assert report["export"]["removed"] == 1 and not stale.exists()

        # '' turns it off.
        assert service.export(str(project), export_dir="") == {}
        assert registry.get(str(project))["build"]["export"] == ""
        assert service.build(str(project), llm_call=FakeLLM())["export"] == {}

    def test_service_prune_reloads_store_and_export(self, project, registry, tmp_path):
        store = KnowledgeStore()
        service = KnowledgeService(store=store, registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb"),
                                                                       "KNOWLEDGE_EXTENSIONS": ["py"]})
        service.build(str(project), llm_call=FakeLLM(), export_dir=".agents/knowledge")
        assert store.get_component("app/util.py") is not None
        (project / "src" / "app" / "util.py").unlink()
        result = service.prune(str(project))
        assert result["count"] == 3 and result["export"]["removed"] == 3
        assert store.get_component("app/util.py") is None
        assert not (project / ".agents" / "knowledge" / "docs" / "app" / "util.md").exists()

    def test_export_folder_is_never_scanned_as_source(self, project, tmp_path):
        cfg = make_config(project, tmp_path)
        cfg.source_root = str(project)
        cfg.export_dir = str(project / "kbcopy")
        (project / "kbcopy").mkdir()
        (project / "kbcopy" / "x.py").write_text("x = 1\n")
        assert not any(f.startswith("kbcopy/") for f in KnowledgeBuilder(cfg).scan())

    def test_module_loads_registered_sources_for_a_project(self, project, registry, tmp_path):
        service = KnowledgeService(store=None, registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb")})
        service.build(str(project), llm_call=FakeLLM())
        module = KnowledgeModule(registry=registry)
        store = module.get_instance()
        assert not store.has_sources()
        loaded = module.ensure_project(str(project))
        assert len(loaded) == 3 and store.get_component("app/util.py")
        assert module.ensure_project(str(project)) == []     # already loaded

    def test_sources_of_other_projects_are_foreign(self, project, registry, tmp_path):
        service = KnowledgeService(store=None, registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb")})
        service.build(str(project), llm_call=FakeLLM())
        own = {s.id for s in registry.sources(str(project))}
        other = tmp_path / "other"
        other.mkdir()
        module = KnowledgeModule(registry=registry)
        module.get_instance()
        module.ensure_project(str(project))     # a server run in `project` loaded its knowledge...
        module.ensure_project(str(other))       # ...then one in `other`, which has none
        assert module.foreign_sources(str(other)) == own
        assert module.foreign_sources(str(project)) == set()

    def test_add_sources_remembers_for_project(self, project, registry, tmp_path):
        kb = tmp_path / "kbsrc"
        kb.mkdir()
        (kb / "a.md").write_text("## Intro\nSome documentation text here.")
        module = KnowledgeModule(registry=registry)
        module.add_sources([str(kb)], base_dir=str(project))
        assert [s.path for s in registry.sources(str(project))] == [str(kb)]
        module.add_sources([str(kb)], base_dir=str(tmp_path), remember=False)
        assert registry.sources(str(tmp_path)) == []


class TestTools:
    def test_status_and_update_tools(self, project, registry, tmp_path, monkeypatch):
        import ai.tools.base as base
        monkeypatch.setattr(base, "PROJECT_ROOT", str(project))
        llm = FakeLLM()
        monkeypatch.setattr(builder_mod, "default_llm_call", lambda model: llm)
        module = KnowledgeModule(registry=registry, config={"KNOWLEDGE_OUTPUT_DIR": str(tmp_path / "kb"),
                                                            "KNOWLEDGE_EXTENSIONS": "py"})
        store = module.get_instance()
        tools = store.tools.get_build_tools()

        status = tools["knowledge_status"]()
        assert status["status"] == "SUCCESS" and status["docs"]["missing"] == 2

        assert tools["update_knowledge"]()["error"] == "No model available to build knowledge."
        store.tools.set_llm(object())
        res = tools["update_knowledge"](max_files=1)
        assert res["status"] == "SUCCESS" and res["done"] == ["app/main.py"] and res["remaining"] == 1
        res = tools["update_knowledge"](paths=["@ROOT/src/app/util.py"])
        assert res["done"] == ["app/util.py"]
        assert store.has_sources() and store.find_symbol("helper")
        assert tools["update_knowledge"](paths=["@ROOT/README.md"])["status"] == "FAILED"

        calls = len(llm.calls)
        res = tools["update_knowledge"](paths=["@ROOT/src/app/util.py"], kinds=["docs", "symbols"])
        assert res["done"] == ["app/util.py"] and len(llm.calls) == calls + 2
        assert "unknown kind" in tools["update_knowledge"](kinds="doc")["error"]


class TestOrchestratorProjectScope:
    """A server keeps one store: a run sees only its own project's knowledge (plus unregistered sources)."""

    def make(self, foreign, source_ids=("ai-docs", "ai-knowledge", "extra")):
        from ai.agents.agent_orchestrator import AgentOrchestrator
        orch = AgentOrchestrator.__new__(AgentOrchestrator)
        orch.knowledge = SimpleNamespace(source_ids=lambda: list(source_ids))
        orch._knowledge_module = SimpleNamespace(foreign_sources=lambda root: set(foreign))
        orch._knowledge_root = "/work/omega"
        return orch

    def test_other_projects_are_left_out(self):
        orch = self.make({"ai-docs", "ai-knowledge"})
        assert orch._project_sources(None) == ["extra"]
        assert orch._project_sources(["ai-docs", "extra"]) == ["extra"]

    def test_nothing_foreign_keeps_the_agent_list(self):
        orch = self.make(set())
        assert orch._project_sources(None) is None
        assert orch._project_sources(["x"]) == ["x"]

    def test_without_project_knowledge_nothing_changes(self):
        from ai.agents.agent_orchestrator import AgentOrchestrator
        orch = AgentOrchestrator.__new__(AgentOrchestrator)
        orch.knowledge = None
        assert orch._project_sources(["x"]) == ["x"]
