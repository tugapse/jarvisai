import json
import os

import pytest

from ai.modules.localize import extract as ex
from ai.modules.localize import inject as inj
from ai.modules.localize import python_literals as pl
from ai.modules.localize.engine import AnswerError, LocalizeEngine, parse_answer
from ai.modules.localize.profile import LocaleProfile
from ai.modules.localize.translate import check_translation
from ai.services.lang_format import format_lang, lang_problem, parse_lang

PROFILE = {
    "profile": "test",
    "source_lang": "en-EN",
    "languages": ["pt-PT"],
    "src": "src",
    "ext": ["py"],
    "catalog": {"dir": "locales", "namespace_overrides": {"cli/__init__.py": "cli.main"}},
    "accessor": {"plain": "_t(\"{key}\")", "with_args": "_t(\"{key}\", {args})", "arg": "{name}={expr}"},
    "helper": {
        "detect": "def _t(",
        "import": "from app.locale import get",
        "code": "def _t(key: str, **kwargs: object) -> str:\n    return get(f\"{namespace}.{key}\", **kwargs)",
    },
}

SOURCE = '''"""Module docstring."""
import sys

HELP = "List the things of this folder"
USAGE = "%(prog)s ACTION [OPTIONS]"


def run(name, items):
    """Function docstring."""
    print(f"Agent {name} undefined.")
    print("\\nDone.")
    print("Not found: " + ", ".join(items))
    log("internal message for logs")
'''


def _project(tmp_path, source=SOURCE, rel="cli/things.py"):
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents" / "locale.json").write_text(json.dumps(PROFILE), encoding="utf-8")
    path = tmp_path / "src" / rel
    path.parent.mkdir(parents=True)
    path.write_text(source, encoding="utf-8")
    return LocaleProfile.load(str(tmp_path))


# --------------------------------------------------------------------------- .lang format

@pytest.mark.parametrize("value, problem", [
    ("Plain text", None),
    ("Two\n\nparagraphs\n  indented", None),
    (" leading", "starts or ends with whitespace or a line break"),
    ("trailing\n", "starts or ends with whitespace or a line break"),
    ("line with spaces  \nnext", "a line ends with spaces"),
    ("see\n// not a comment", "a line starts with '//'"),
    ("x\n@[other.key]", "a line looks like a key"),
    ("", "empty value"),
])
def test_lang_problem(value, problem):
    assert lang_problem("group.key", value) == problem


def test_lang_round_trip():
    entries = [("a.b", "One"), ("c.d", "Two\n\n  three")]
    assert parse_lang(format_lang(entries)) == dict(entries)


# --------------------------------------------------------------------------- python literals

def test_candidates_skip_docstrings_usage_and_identifiers():
    texts = [pl.render(lit, {})[0] for lit in pl.candidates(pl.index(SOURCE))]
    assert "List the things of this folder" in texts
    assert "Agent {name} undefined." in texts
    assert "Not found: {items}" in texts
    assert "\nDone." in texts
    assert not any("docstring" in t for t in texts)
    assert "%(prog)s ACTION [OPTIONS]" not in texts


def test_helper_and_identifiers_are_not_candidates():
    code = 'def _t(key):\n    return get(f"cli.memory.{key}")\nA = "a/b.py"\nB = "Deleted"\n'
    assert [pl.render(l, {})[0] for l in pl.candidates(pl.index(code))] == ["Deleted"]


def test_skip_calls():
    code = 'func.log(f"Loaded {n} files")\nx.func.debug("Debug text here")\nprint("Shown to the user")\n'
    texts = [pl.render(l, {})[0] for l in pl.candidates(pl.index(code, ["func.log", "func.debug"]))]
    assert texts == ["Shown to the user"]


def test_render_placeholders_and_braces():
    lit = pl.index('x = f"{size:.1f} MB of {{data}} for {user.name!r}"')[0]
    text, placeholders = pl.render(lit, {"user.name": "user"})
    assert text == "{size:.1f} MB of {{data}} for {user!r}"
    assert placeholders == {"size": "size", "user": "user.name"}
    assert text.format(size=2.0, user="x") == "2.0 MB of {data} for 'x'"


def test_locate_by_text_inside_a_statement():
    literals = pl.index(SOURCE)
    lit = pl.locate(literals, "List the things of this folder", 'HELP = "List the things of this folder"')
    assert lit.source == '"List the things of this folder"'


# --------------------------------------------------------------------------- extract checks

def _candidates():
    literals = pl.index(SOURCE)
    return literals, pl.candidates(literals)


def _number(candidates, text):
    return next(i for i, lit in enumerate(candidates, 1) if pl.render(lit, {})[0] == text)


def test_answer_by_candidate_number_with_rename():
    literals, cands = _candidates()
    n = _number(cands, "Not found: {items}")
    raw = ex.parse_answer({"error.not_found": f"{n}\nitems = names"})
    accepted, rejected = ex.collect(raw, SOURCE, {}, literals=literals, candidates=cands)
    item = accepted["error.not_found"]
    assert not rejected
    assert item.text == "Not found: {names}"
    assert item.placeholders == {"names": '", ".join(items)'}
    assert item.source == '"Not found: " + ", ".join(items)'


def test_text_already_injected_is_skipped_not_rejected():
    literals, cands = _candidates()
    raw = [{"key": "status.saved", "text": "Pattern saved"}, {"key": "help.y", "text": "Not in the file"}]
    accepted, rejected = ex.collect(raw, SOURCE, {"status.saved": "Pattern saved"}, literals=literals,
                                    candidates=cands)
    assert not accepted
    assert [r["key"] for r in rejected] == ["help.y"]


def test_edge_whitespace_stays_out_of_the_catalog():
    literals, cands = _candidates()
    raw = [{"key": "status.done", "id": _number(cands, "\nDone.")}]
    item = ex.collect(raw, SOURCE, {}, literals=literals, candidates=cands)[0]["status.done"]
    assert (item.lead, item.text, item.trail) == ("\n", "Done.", "")


def test_rejections_and_duplicates():
    literals, cands = _candidates()
    n = _number(cands, "List the things of this folder")
    raw = [
        {"key": "help.list", "id": n},
        {"key": "help.again", "id": n},                       # same literal: skipped
        {"key": "bad key", "id": n},
        {"key": "help.x", "id": 999},
        {"key": "help.y", "text": "A paraphrase of nothing in the file"},
        {"key": "help.used", "id": _number(cands, "\nDone.")},  # key taken in the catalog: a suffix
    ]
    accepted, rejected = ex.collect(raw, SOURCE, {"help.used": "Other text"}, literals=literals, candidates=cands)
    assert list(accepted) == ["help.list", "help.used_2"]
    assert {r["key"] for r in rejected} == {"bad key", "help.x", "help.y"}
    # while retries are left, a taken key goes back to the model to be named again
    accepted, rejected = ex.collect(raw, SOURCE, {"help.used": "Other text"}, literals=literals, candidates=cands,
                                    rename_taken=False)
    assert list(accepted) == ["help.list"]
    taken = next(r for r in rejected if r["key"] == "help.used")
    assert "taken by another text ('Other text')" in taken["reason"]


def test_answer_parser_accepts_keys_without_brackets():
    assert parse_answer("help.list\n1\n\nerror.x\n24\nvalue1 = memory_id\n") == \
        {"help.list": "1", "error.x": "24\nvalue1 = memory_id"}
    assert parse_answer("```\n@[a.b]\nx\n```") == {"a.b": "x"}
    assert parse_answer("") == {}
    assert parse_answer("@[a.b]\n1\n\nc.d\n2", loose=True) == {"a.b": "1", "c.d": "2"}
    with pytest.raises(AnswerError):
        parse_answer("I could not find any strings.")


# --------------------------------------------------------------------------- inject

def test_deterministic_inject_and_helper(tmp_path):
    profile = _project(tmp_path)
    literals, cands = _candidates()
    raw = [{"key": "help.list", "id": _number(cands, "List the things of this folder")},
           {"key": "error.agent", "id": _number(cands, "Agent {name} undefined.")},
           {"key": "status.done", "id": _number(cands, "\nDone.")}]
    items = list(ex.collect(raw, SOURCE, {}, literals=literals, candidates=cands)[0].values())
    result = inj.deterministic(profile, SOURCE, items)
    code = inj.insert_helper(profile, result.code, "cli.things")
    assert 'HELP = _t("help.list")' in code
    assert 'print(_t("error.agent", name=name))' in code
    assert 'print(("\\n" + _t("status.done")))' in code
    assert code.index("from app.locale import get") < code.index("def _t(") < code.index("HELP =")
    assert inj.check_code(profile, code, "cli/things.py", ["help.list", "error.agent", "status.done"]) is None
    assert "help.list" in inj.check_code(profile, code, "cli/things.py", ["error.agent", "status.done"])


def test_repeated_literal_goes_to_the_model(tmp_path):
    profile = _project(tmp_path)
    code = 'a = "Same text here"\nb = "Same text here"\n'
    item = ex.Item(key="label.same", text="Same text here", source='"Same text here"')
    result = inj.deterministic(profile, code, [item])
    assert result.code == code and [i.key for i in result.leftovers] == ["label.same"]


def test_apply_edits_needs_unique_old():
    code = 'x = "a"\ny = "a"\nz = "b"\n'
    new, problems = inj.apply_edits(code, [{"old": '"a"', "new": "A"}, {"old": 'z = "b"', "new": 'z = B'}])
    assert new == 'x = "a"\ny = "a"\nz = B\n'
    assert problems and "2 times" in problems[0]


# --------------------------------------------------------------------------- translate

@pytest.mark.parametrize("source, translation, ok", [
    ("Agent {agent} undefined.", "Agente {agent} não definido.", True),
    ("Agent {agent} undefined.", "Agente não definido.", False),
    ("Usage: %(prog)s", "Uso: %(prog)s", True),
    ("Usage: %(prog)s", "Uso:", False),
    ("Two\nlines", "Duas linhas", False),
    ("Text", "", False),
    ("Updated {n} item{s}.", "{n} item{s} atualizado{s}.", True),    # a named field twice
    ("{} of {}", "{} de {} {}", False),                               # positional: the count stays
])
def test_check_translation(source, translation, ok):
    assert (check_translation("a.b", source, translation) is None) == ok


# --------------------------------------------------------------------------- engine, end to end

class FakeModel:
    """Answers like a model would, from the task in the messages."""

    def __call__(self, messages, system):
        task = messages[1]["content"]
        if "PICK THE USER-FACING STRINGS" in task:
            cands = messages[-1]["content"]
            numbers = {}
            for block in cands.split("\n\n@["):
                head, _, rest = block.partition("]")
                text = rest.strip().split("\n")[-1]
                numbers[text] = head.lstrip("CANDIDATES:\n@[")
            wanted = [("help.list", "List the things of this folder", True),
                      ("error.agent", "Agent {name} undefined.", True),
                      ("help.done", "Done.", False)]           # without @[...], as models do
            return "\n\n".join((f"@[{key}]" if brackets else key) + f"\n{numbers[text]}"
                                 for key, text, brackets in wanted if text in numbers)
        if "TRANSLATE A STRING CATALOG" in task:
            catalog = parse_lang(messages[-1]["content"].split("CATALOG:\n", 1)[1])
            return format_lang((k, "PT " + v) for k, v in catalog.items())
        raise AssertionError("unexpected task")


def test_extract_inject_translate(tmp_path):
    profile = _project(tmp_path)
    (tmp_path / "src" / "cli" / "empty.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "src" / "cli" / "manual.py").write_text("def _t(key):\n    return key\n", encoding="utf-8")
    engine = LocalizeEngine(profile, llm_call=FakeModel())

    report = engine.run("extract")
    status = {r["file"]: r["status"] for r in report["results"]}
    assert status == {"cli/empty.py": "empty", "cli/manual.py": "adopted", "cli/things.py": "ok"}
    catalog = parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert catalog == {"help.list": "List the things of this folder",
                       "error.agent": "Agent {name} undefined.", "help.done": "Done."}
    assert engine.plan("extract") == []                       # nothing left to do

    engine.run("inject")
    code = (tmp_path / "src" / "cli" / "things.py").read_text(encoding="utf-8")
    assert '_t("error.agent", name=name)' in code and 'def _t(' in code
    compile(code, "things.py", "exec")
    assert engine.plan("extract") == [] and engine.plan("inject") == []

    engine.run("translate")
    pt = parse_lang((tmp_path / "locales" / "pt-PT" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert pt["error.agent"] == "PT Agent {name} undefined."
    assert engine.translate_plan("pt-PT") == {}


def test_reset_removes_only_extracted_keys(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    catalog = tmp_path / "locales" / "en-EN" / "cli" / "things.lang"
    catalog.parent.mkdir(parents=True)
    catalog.write_text("@[manual.key]\nWritten by hand\n", encoding="utf-8")
    engine.run("extract")
    engine.run("translate")
    assert engine.reset_file("cli/things.py") == 6          # 3 keys in en-EN and pt-PT
    assert parse_lang(catalog.read_text(encoding="utf-8")) == {"manual.key": "Written by hand"}
    assert not (tmp_path / "locales" / "pt-PT" / "cli" / "things.lang").exists() or \
        "help.list" not in parse_lang((tmp_path / "locales" / "pt-PT" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert engine.status("extract", "cli/things.py") == "missing"


def test_ignore_drops_keys_and_is_remembered(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    assert engine.ignore("cli/things.py", ["help.done", "nope.key"]) == {"dropped": ["help.done"], "unknown": ["nope.key"]}
    catalog = parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert "help.done" not in catalog and "help.list" in catalog
    engine.run("extract", files=["cli/things.py"], reset=True)     # the model proposes it again: no candidate
    assert "help.done" not in parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))
    engine.run("inject")
    with pytest.raises(ValueError):
        engine.ignore("cli/things.py", ["help.list"])


def test_prune_forgets_excluded_files(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    profile.exclude.append("cli/things.py")
    report = engine.run("extract")
    assert report["pruned"] == ["cli/things.py"]
    assert not (tmp_path / "locales" / "en-EN" / "cli" / "things.lang").exists()
    assert "cli/things.py" not in engine.state["extract"]


def test_reextract_removes_strings_gone_from_the_code(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    engine.run("translate")
    path = tmp_path / "src" / "cli" / "things.py"
    path.write_text(path.read_text(encoding="utf-8").replace('    print("\\nDone.")\n', ""), encoding="utf-8")
    report = engine.run("extract")
    assert report["results"][0]["removed"] == 1
    for lang in ("en-EN", "pt-PT"):
        entries = parse_lang((tmp_path / "locales" / lang / "cli" / "things.lang").read_text(encoding="utf-8"))
        assert "help.done" not in entries and "help.list" in entries


def test_check_report(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    engine.run("translate")
    pt = tmp_path / "locales" / "pt-PT" / "cli" / "things.lang"
    pt.write_text(pt.read_text(encoding="utf-8").replace("{name}", "{nome}") + "\n@[old.key]\nVelho\n", encoding="utf-8")
    en = tmp_path / "locales" / "en-EN" / "cli" / "extra.lang"
    en.write_text("@[system.prompt]\nYou are a helpful assistant. Output only JSON.\n", encoding="utf-8")
    report = engine.check()
    assert [s["key"] for s in report["suspicious"]] == ["cli.extra.system.prompt"]
    info = report["languages"]["pt-PT"]
    assert info["orphans"] == ["cli.things.old.key"]
    assert [m["key"] for m in info["mismatched"]] == ["cli.things.error.agent"]
    assert info["missing"] == 1


def test_inject_refuses_a_file_changed_since_extract(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    path = tmp_path / "src" / "cli" / "things.py"
    path.write_text(path.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    result = engine.inject_file("cli/things.py")
    assert result["status"] == "error" and "extract it again" in result["error"]


def test_state_dir_is_configurable(tmp_path):
    profile = LocaleProfile.from_dict(str(tmp_path), {**PROFILE, "state_dir": "i18n/state"})
    assert profile.state_path("state.json") == os.path.join(str(tmp_path), "i18n", "state", "state.json")
    assert LocaleProfile.from_dict(str(tmp_path), PROFILE).state_path() == os.path.join(str(tmp_path), ".agents", "locale")


def test_profile_namespaces(tmp_path):
    profile = _project(tmp_path)
    assert profile.namespace("cli/memory.py") == "cli.memory"
    assert profile.namespace("modules/knowledge/__init__.py") == "modules.knowledge"
    assert profile.namespace("cli/__init__.py") == "cli.main"
    assert profile.catalog_path("cli.memory", "pt-PT") == os.path.join(str(tmp_path), "locales", "pt-PT", "cli", "memory.lang")


def test_helper_goes_after_the_last_leading_import(tmp_path):
    profile = _project(tmp_path)
    code = ('import os\nimport sys\n\nsys.path.insert(0, "x")\n\nfrom pkg import thing\n\n'
            'def run():\n    return _t("help.list")\n')
    out = inj.insert_helper(profile, code, "cli.things")
    assert out.index("sys.path.insert") < out.index("from pkg import thing") < out.index("def _t")
    compile(out, "x.py", "exec")


def test_helper_dependencies_are_not_localized(tmp_path):
    profile = _project(tmp_path)
    src = tmp_path / "src"
    (src / "__init__.py").write_text("", encoding="utf-8")
    (src / "loc.py").write_text("from src import util\n\ndef get(key):\n    from src import late\n", encoding="utf-8")
    (src / "util.py").write_text("print('Hello there, user.')\n", encoding="utf-8")
    (src / "late.py").write_text("print('Hello there, user.')\n", encoding="utf-8")
    profile.helper_import = "from src.loc import get"
    assert inj.helper_dependencies(profile) == {"__init__.py", "loc.py", "util.py"}
    assert "util.py" not in LocalizeEngine(profile, llm_call=FakeModel()).scan()


def test_repeated_literal_is_replaced_everywhere_when_all_are_literals(tmp_path):
    profile = _project(tmp_path)
    profile.skip_calls = ["func.log"]
    item = ex.Item(key="error.missing", text="Path is required.", source='"Path is required."', placeholders=[])
    code = 'def a():\n    raise ValueError("Path is required.")\n\ndef b():\n    raise ValueError("Path is required.")\n'
    out = inj.deterministic(profile, code, [item], python=True)
    assert out.applied == ["error.missing"] and out.code.count('_t("error.missing")') == 2
    logged = code + '\ndef c():\n    func.log("Path is required.")\n'
    assert inj.deterministic(profile, logged, [item], python=True).leftovers == [item]


def test_standalone_scripts_are_left_alone(tmp_path):
    profile = _project(tmp_path)
    script = 'import sys\n\ndef main():\n    print("Hello there, user.")\n\nif __name__ == "__main__":\n    main()\n'
    assert inj.standalone_script(profile, script)
    assert not inj.standalone_script(profile, "from src import x\n" + script)
    assert not inj.standalone_script(profile, "from . import x\n" + script)
    assert not inj.standalone_script(profile, 'print("Hello there, user.")\n')


def test_maintenance_after_inject(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    engine.run("inject")
    path = tmp_path / "src" / "cli" / "things.py"
    code = path.read_text(encoding="utf-8")
    assert "def _t(" in code
    # a string removed and nothing new: the file is not "adopted", the removed key goes away
    path.write_text(code.replace('_t("help.done")', '"done"'), encoding="utf-8")
    report = engine.run("extract")
    assert engine.status("extract", "cli/things.py") == "ok"
    catalog = parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert "help.done" not in catalog and "help.list" in catalog and "error.agent" in catalog
    assert report["results"][0]["removed"] == 1
    assert engine.status("inject", "cli/things.py") == "ok"


def test_helper_goes_after_a_docstring_that_mentions_the_accessor(tmp_path):
    profile = _project(tmp_path)
    code = '"""\nUses _t("help.list") everywhere.\n"""\n\nimport os\n\nX = 1\n'
    out = inj.insert_helper(profile, code, "cli.things")
    assert out.startswith('"""') and out.index("import os") < out.index("def _t")


def test_translation_avoids_words_of_the_profile():
    avoid = {"padrão": "'predefinição'", r"\w{3,}(?<!com)ando": "'a' + infinitive"}
    assert "uses 'padrão'" in check_translation("k", "default value", "valor padrão", avoid)
    assert "uses 'Carregando'" in check_translation("k", "Loading", "Carregando", avoid)
    assert check_translation("k", "When the command ends", "Quando o comando acabar", avoid) is None


def test_translate_redoes_translations_the_checks_reject(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    engine.run("translate")
    pt = tmp_path / "locales" / "pt-PT" / "cli" / "things.lang"
    pt.write_text(pt.read_text(encoding="utf-8").replace("{name}", "{nome}"), encoding="utf-8")
    assert list(engine.translate_plan("pt-PT").get("cli.things", {})) == ["error.agent"]
    engine.run("translate")
    entries = parse_lang(pt.read_text(encoding="utf-8"))
    assert "{name}" in entries["error.agent"] and len(entries) == len(set(entries))
    assert engine.translate_plan("pt-PT") == {}


def test_translate_splits_a_batch_the_model_fails_whole(tmp_path):
    """A model that can't take a big catalog echoes the example: the batch is translated in halves."""
    sizes = []

    def small_only(messages, system):
        catalog = parse_lang(messages[-1]["content"].split("CATALOG:\n", 1)[1])
        sizes.append(len(catalog))
        if len(catalog) > 10:
            return "@[cli.memory.help.list]\nListar as memórias"
        return format_lang((k, "PT " + v) for k, v in catalog.items())

    engine = LocalizeEngine(_project(tmp_path), llm_call=small_only, max_retries=0)
    batch = {f"cli.things.label.item{i}": f"Item {i}" for i in range(24)}
    result = engine.translate_batch("pt-PT", batch, ["cli.things"])
    assert result["translated"] == 24 and not result["rejected"] and result["error"] is None
    assert sizes == [24, 12, 6, 6, 12, 6, 6]
    pt = parse_lang((tmp_path / "locales" / "pt-PT" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert pt["label.item23"] == "PT Item 23" and len(pt) == 24


def test_translate_does_not_split_below_the_minimum(tmp_path):
    calls = []
    engine = LocalizeEngine(_project(tmp_path), llm_call=lambda m, s: calls.append(1) or "", max_retries=0)
    batch = {f"cli.things.label.item{i}": f"Item {i}" for i in range(7)}
    result = engine.translate_batch("pt-PT", batch, ["cli.things"])
    assert result["translated"] == 0 and len(result["rejected"]) == 7 and len(calls) == 1


# --------------------------------------------------------------------------- revert

def test_revert_puts_the_original_literal_back_and_ignores_it(tmp_path):
    profile = _project(tmp_path)
    engine = LocalizeEngine(profile, llm_call=FakeModel())
    engine.run("extract")
    engine.run("inject")
    path = tmp_path / "src" / "cli" / "things.py"
    done, undefined = "help.done", "error.agent"
    result = engine.revert("cli/things.py", [done, undefined, "nope.key"])
    assert result == {"reverted": [done, undefined], "unknown": ["nope.key"]}
    code = path.read_text(encoding="utf-8")
    assert 'print("\\nDone.")' in code and 'print(f"Agent {name} undefined.")' in code
    catalog = parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))
    assert done not in catalog and undefined not in catalog
    assert engine.status("inject", "cli/things.py") == "ok"
    engine.run("extract", files=["cli/things.py"])        # not proposed again
    assert done not in parse_lang((tmp_path / "locales" / "en-EN" / "cli" / "things.lang").read_text(encoding="utf-8"))




@pytest.mark.parametrize("code, text, expected", [
    ('x = _t("k")\n', "data:", 'x = "data:"\n'),
    ('ok = line.startswith((_t("k") + " "))\n', "data:", 'ok = line.startswith("data: ")\n'),
    ('print("\\n" + _t("k"))\n', "Done.", 'print("\\nDone.")\n'),
    ('x = _t("k")\n', 'Keep {{x}} · "q"…', 'x = "Keep {{x}} · \\"q\\"…"\n'),
    ('self.emit(self._t("k", agent=a.name, n=len(x)))\n', "Agent {agent}: {n:>3} {{raw}}",
     'self.emit(f"Agent {a.name}: {len(x):>3} {{raw}}")\n'),
    ('m = _t("k", d=d["x"])\n', "Got {d}", "m = f'Got {d[\"x\"]}'\n"),
])
def test_revert_python(tmp_path, code, text, expected):
    profile = _project(tmp_path)
    new, written = inj.revert_python(profile, code, "k", text)
    assert new == expected and written
    compile(new, "x.py", "exec")


def test_data_uses_finds_lookups_the_code_reads_as_data(tmp_path):
    profile = _project(tmp_path)
    code = '''
def f(line, state, label, base):
    if line.startswith((_t("status.data_prefix") + " ")):
        pass
    active = state == _t("status.running")
    open(os.path.join(base, _t("status.file_name", n=1)))
    tail = line.split("\\n" + _t("error.traceback"))[0]
    same = label == _t("status.ok") or _t("status.ok") == _t("status.ok")
    print(_t("status.shown"))
'''
    uses = dict(inj.data_uses(profile, code))
    assert set(uses) == {"status.data_prefix", "status.running", "status.file_name", "error.traceback", "status.ok"}
    assert "startswith" in uses["status.data_prefix"] and "path" in uses["status.file_name"]


@pytest.mark.parametrize("text, flagged", [
    ("data:", True), ("data: [DONE]", True), ("Bearer", True), ("Authorization", True),
    ("____@tool call:{name}", True), ("{action}-{index}.png", True), ("chat_history_{stamp}.json", True),
    ("Saved to {path}", False), ("Read the file data: it is fine", False),
    ("You are a helpful assistant.", True), ("You will be given a file.", True),
    ("You already have a project with this name.", False), ("You can restore them from the Trash.", False),
    ("You are about to delete it.", False),
])
def test_suspicious_protocol_texts(text, flagged):
    from ai.modules.localize.engine import _suspicious
    assert bool(_suspicious(text)) == flagged


def test_render_check_groups_by_file_with_commands():
    import re
    from ai.cli.localize_check import render_check
    report = {
        "keys": 10, "failed": [],
        "suspicious": [
            {"key": "app.a.x", "local_key": "x", "file": "app/a.ts", "text": "You are a bot", "reason": "prompt",
             "action": "ignore"},
            {"key": "app.a.y", "local_key": "y", "file": "app/a.ts", "text": "Output only JSON", "reason": "prompt",
             "action": "ignore"},
            {"key": "app.b.z", "local_key": "z", "file": "app/b.ts", "text": "ok", "reason": "compares",
             "action": "revert"},
        ],
        "rejected": [{"file": "app/c.ts", "key": "k1", "reason": "not found"},
                     {"file": "app/c.ts", "key": "k2", "reason": "not found"}],
        "languages": {"pt-PT": {"missing": 2, "orphans": [], "mismatched": []}},
    }
    text = re.sub(r"\x1b\[[0-9;]*m", "", render_check(report, width=120))
    assert "$ ai localize ignore app/a.ts x y" in text
    assert "$ ai localize revert app/b.ts z" in text
    assert "$ ai localize extract --files app/c.ts --force" in text
    assert "k1, k2" in text and "$ ai localize translate --to pt-PT" in text
    assert text.index("revert app/b.ts") < text.index("ignore app/a.ts") < text.index("app/c.ts")
