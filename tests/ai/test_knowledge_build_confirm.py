"""`ai knowledge build`: a summary of the files it will touch, then y/n, before the model loads."""

import re
from types import SimpleNamespace

import pytest

from ai.cli import knowledge, knowledge_view as view
from ai.modules.knowledge.builder import KnowledgeBuilder
from ai.core.lazy_model import LazyModel
from modules.knowledge.test_knowledge_builder import FakeLLM, make_config, project  # noqa: F401  (fixture)

ANSI = re.compile(r"\033\[[0-9;]*m")


def plain(text):
    return ANSI.sub("", text)


FILES = ["app/main.py", "app/util.py"]


def builder(project, tmp_path, llm=None):
    return KnowledgeBuilder(make_config(project, tmp_path), llm_call=llm or FakeLLM())


def test_preview_matches_what_run_does_without_calling_the_model(project, tmp_path):
    calls = []
    fake = FakeLLM()
    b = builder(project, tmp_path, llm=lambda m, s: calls.append(m) or fake(m, s))
    preview = b.preview()
    assert calls == []
    assert [i["file"] for i in preview["files"]] == FILES
    assert preview["calls"] == sum(len(i["kinds"]) for i in preview["files"]) > 0
    report = b.run()
    assert report["done"] == FILES and len(calls) == preview["calls"]
    assert builder(project, tmp_path).preview()["files"] == []  # up to date now


def test_preview_honours_max_and_force(project, tmp_path):
    b = builder(project, tmp_path)
    b.run()
    p = b.preview(mode="all", max_files=1)
    assert len(p["files"]) == 1 and p["remaining"] == 1 and p["planned"] == 2
    assert view._reason(p["files"][0]) == "forced"  # up to date, regenerated anyway


def test_summary_lists_files_kinds_and_reasons(project, tmp_path):
    preview = builder(project, tmp_path).preview()
    text = plain(view.render_summary(preview, str(project), "changed", width=100))
    assert "knowledge build" in text and "╭─" in text and "╰" in text
    assert "2 files to process" in text and "app/main.py" in text and "new" in text


def test_summary_counts_files_beyond_the_list():
    files = [{"file": f"f{i}.py", "kinds": ["docs"], "status": {"docs": "missing"}} for i in range(20)]
    preview = {"files": files, "calls": 20, "remaining": 0, "source_root": "/p", "output": "/p/out", "extensions": "py"}
    text = plain(view.render_summary(preview, "/p", "all", width=100))
    assert f"+{20 - view.MAX_LISTED} more" in text


def test_reason_marks_forced_files():
    assert view._reason({"kinds": ["docs"], "status": {"docs": "ok"}}) == "forced"
    assert view._reason({"kinds": ["docs", "knowledge"], "status": {"docs": "outdated", "knowledge": "missing"}}) == "changed, new"


@pytest.mark.parametrize("answer,expected", [("y", True), ("yes", True), ("s", True), ("n", False), ("", False)])
def test_confirm_answers(answer, expected, capsys):
    assert knowledge.confirm("?", ask=lambda _: answer, interactive=True) is expected


def test_confirm_without_terminal_is_no(capsys):
    assert knowledge.confirm("?", ask=lambda _: "y", interactive=False) is False
    assert "--yes" in capsys.readouterr().out


def test_confirm_interrupted_is_no():
    def boom(_):
        raise KeyboardInterrupt
    assert knowledge.confirm("?", ask=boom, interactive=True) is False


def test_done_rule():
    assert "✓ Done in" in plain(view.render_done({"done": ["a"], "failed": [], "seconds": 3, "output": "/o"}, width=80))
    assert "1 file failed" in plain(view.render_done({"done": [], "failed": [{}], "seconds": 3, "output": "/o"}, width=80))


def test_lazy_model_loads_only_when_used():
    loads = []
    real = SimpleNamespace(chat=lambda m: "hi")
    lazy = LazyModel(lambda: loads.append(1) or real)
    assert bool(lazy) and loads == []
    assert lazy.chat([]) == "hi" and loads == [1]
    lazy.intercept_tools = False
    assert real.intercept_tools is False


def test_lazy_model_without_model_raises():
    with pytest.raises(RuntimeError):
        LazyModel(lambda: None).chat
