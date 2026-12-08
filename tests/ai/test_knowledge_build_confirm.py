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
    assert "No outputs of deleted or moved sources to remove" in text


def test_summary_and_question_show_the_outputs_to_remove(project, tmp_path):
    builder(project, tmp_path).run()
    (project / "src" / "app" / "util.py").unlink()
    preview = builder(project, tmp_path).preview()
    text = plain(view.render_summary(preview, str(project), "changed", width=100))
    assert "3 outputs to remove" in text and "1 source deleted or moved" in text
    assert text.index("╰") < text.index("to remove")   # right below the card
    assert "files to process" not in text           # nothing to generate
    assert "Remove 3 outputs" in plain(view.render_question(preview))
    preview["files"], preview["calls"] = [{"file": "app/main.py", "kinds": ["docs"], "status": {"docs": "ok"}}], 1
    assert "for 1 file and remove 3 outputs" in plain(view.render_question(preview))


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


class _Tty:
    def __init__(self, tty=True):
        self.tty, self.text = tty, ""

    def isatty(self):
        return self.tty

    def write(self, s):
        self.text += s

    def flush(self):
        pass


def test_busy_spins_on_a_terminal_and_clears_the_line():
    import time
    from ai.cli.knowledge_view import Busy
    stream = _Tty()
    busy = Busy(stream=stream, interval=0.01)
    busy.start("Preparing the knowledge build")
    time.sleep(0.05)
    busy.update("Looking for files to build")
    time.sleep(0.05)
    busy.stop()
    assert "Preparing the knowledge build…" in stream.text and "Looking for files to build…" in stream.text
    assert stream.text.endswith("\r\033[2K") and not busy.active
    busy.stop()     # a second stop does nothing


def test_busy_stays_quiet_without_a_terminal():
    from ai.cli.knowledge_view import Busy
    stream = _Tty(tty=False)
    busy = Busy(stream=stream)
    busy.start("Preparing")
    busy.stop()
    assert stream.text == "" and not busy.active


def test_eta_has_a_files_and_a_session_estimate():
    now = [0.0]
    eta = view.Eta(calls=4, clock=lambda: now[0])
    now[0] = 60                      # first call: 60 s of model time, 60 s of wall time
    first = eta.finish(60)
    assert first == {"files": 3.0, "session": 3.0}
    now[0] = 360                     # second call: the model took 60 s, but it waited 4 more minutes
    second = eta.finish(60)
    assert second["files"] == 2.0 and second["session"] == 10.0
    now[0] = 400
    assert eta.finish(40)["session"] == 40 / 60     # follows the latest call, not the average
    assert eta.finish(10) == {"files": 0.0, "session": 0.0}


def test_progress_line_shows_both_estimates():
    event = {"event": "done", "index": 1, "total": 2, "kind": "docs", "file": "a.py", "seconds": 60}
    line = ANSI.sub("", view.render_progress(event, {"files": 2.0, "session": 10.0}))
    assert line.endswith("60s · ETA 2.0m · session 10.0m")
    assert "ETA" not in view.render_progress(event, {"files": 0.0, "session": 0.0})
