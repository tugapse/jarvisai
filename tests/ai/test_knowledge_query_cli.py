"""ai knowledge search|show|links|doc|symbol|shell: argument parsing, lookups and the shell."""
import json
import re
from types import SimpleNamespace
from unittest.mock import MagicMock

from ai.cli import knowledge_query, knowledge_results_view as view
from ai.cli import parse_args
from ai.cli.knowledge_shell import KnowledgeShell, agent_command, parse_line

ANSI = re.compile(r"\x1b\[[0-9;]*m")

HIT = {"path": "beta:src/main.py", "project": "beta", "kind": "component", "name": "main", "type": "service",
       "summary": "Sends invoices by email.", "score": 1.0, "stale": False,
       "sections": [{"heading": "Usage", "snippet": "call send()"}], "symbols": [{"name": "Invoicer"}]}
CARD = {"path": "src/main.py", "project": "beta", "type": "service", "summary": "Sends invoices by email.",
        "symbols": [{"name": "Invoicer", "kind": "Class", "signature": "class Invoicer:", "description": "Sends."}],
        "uses": ["src/util.py"], "used_by": [], "file": "/p/beta/src/main.py"}


def plain(text):
    return ANSI.sub("", text)


def fake_explorer(**kw):
    ex = MagicMock()
    ex.project = None
    ex.top_k = 8
    ex.semantic.return_value = False
    ex.search.return_value = [HIT]
    ex.show.return_value = CARD
    ex.links.return_value = {"path": "src/main.py", "project": "beta", "uses": [{"relation": "imports", "path": "src/util.py"}]}
    ex.doc.return_value = {"path": "src/main.md", "project": "beta", "title": "Main", "sections": ["Usage"], "overview": "Hi"}
    ex.symbol.return_value = []
    ex.projects.return_value = [{"project": "beta", "path": "/p/beta", "components": 2, "docs": 1, "symbols": 3}]
    for k, v in kw.items():
        setattr(ex, k, v)
    return ex


def args(**kw):
    return SimpleNamespace(**kw)


def test_parse_args_sets_the_action():
    _, ns = parse_args(argv=["knowledge", "search", "how", "are", "sessions", "saved", "-P", "ai", "-n", "3", "--json"])
    assert ns.knowledge_query_action == "search" and ns.kq_words == ["how", "are", "sessions", "saved"]
    assert ns.kq_project == "ai" and ns.kq_top == 3 and ns.kq_json
    _, ns = parse_args(argv=["knowledge", "links", "ai:x.py", "--in"])
    assert ns.knowledge_query_action == "links" and ns.kq_ref == "ai:x.py" and ns.kq_direction == "in"
    _, ns = parse_args(argv=["knowledge", "doc", "x.py", "Look", "here"])
    assert ns.kq_section == ["Look", "here"]


def test_search_renders_numbered_hits():
    out = []
    code = knowledge_query.run_lookup(fake_explorer(), "search", args(kq_words=["invoices"]), out.append)
    text = plain(out[0])
    assert code == 0
    assert "1  beta:src/main.py  component  1.00" in text
    assert "§ Usage — call send()" in text and "Invoicer" in text


def test_search_as_json():
    out = []
    knowledge_query.run_lookup(fake_explorer(), "search", args(kq_words=["invoices"], kq_json=True), out.append)
    data = json.loads(out[0])
    assert data["query"] == "invoices" and data["results"][0]["path"] == "beta:src/main.py"


def test_show_and_missing_exit_codes():
    out = []
    assert knowledge_query.run_lookup(fake_explorer(), "show", args(kq_ref="1"), out.append) == 0
    assert "class Invoicer:" in plain(out[0]) and "src/util.py" in plain(out[0])
    ex = fake_explorer()
    ex.show.return_value = None
    assert knowledge_query.run_lookup(ex, "show", args(kq_ref="nope.py"), out.append) == 1
    assert "'nope.py'" in plain(out[-1])
    assert knowledge_query.run_lookup(fake_explorer(), "symbol", args(kq_ref="Zed"), out.append) == 1


def test_shell_parse_line():
    assert parse_line("").name == "empty"
    assert parse_line("how are sessions saved").name == "search"
    assert (parse_line("3").name, parse_line("3").args) == ("show", ["3"])
    cmd = parse_line(":links 2 in")
    assert (cmd.name, cmd.args) == ("links", ["2", "in"])
    assert parse_line("/q").name == "quit"
    assert parse_line(":doc 1 Look here").text == "1 Look here"
    assert parse_line(":wat").name == "unknown"


def test_shell_runs_commands_until_quit():
    out, calls = [], []
    ex = fake_explorer()
    ex.ask_prompt.return_value = "who? + results"
    shell = KnowledgeShell(ex, out=out.append, run_agent=lambda cmd: calls.append(cmd) or 0)
    lines = iter(["invoices", "1", ":links 1 sideways", ":doc 1 Usage", ":ask who?", ":quit", "never"])
    shell.run(read=lambda prompt: next(lines))
    ex.search.assert_called_once_with("invoices")
    ex.show.assert_called_once_with("1")
    ex.links.assert_not_called()                      # bad direction is refused
    ex.doc.assert_called_once_with("1", "Usage")
    assert calls == [agent_command("who? + results")]
    assert calls[0][-3:] == ["knowledge", "query", "who? + results"]


def test_shell_stops_on_ctrl_d():
    shell = KnowledgeShell(fake_explorer(), out=lambda s: None)

    def read(prompt):
        raise EOFError

    shell.run(read=read)  # returns instead of raising


def test_projects_view_marks_the_scope():
    text = plain(view.render_projects([{"project": "beta", "path": "/p/beta", "components": 2, "docs": 1, "symbols": 3}],
                                      current="beta"))
    assert "beta" in text and "●" in text
