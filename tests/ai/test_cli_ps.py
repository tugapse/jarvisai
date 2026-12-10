"""``ai ps`` / ``ai sessions running``: listing the running JARVIS instances."""
import json
import os
import re
from datetime import datetime
from types import SimpleNamespace

import pytest

from ai.cli import parse_args, ps
from ai.cli import knowledge_view as view
from ai.main import _instance_command, _instance_mode
from ai.services.process_manager import ProcessManager

ANSI = re.compile(r"\x1b\[[0-9;]*m")
NOW = datetime(2026, 12, 5, 22, 30, 0)
MAINTENANCE = ["list_sessions", "list_running", "knowledge_list"]

AGENT = {"pid": "200", "mode": "agent", "cwd": os.path.join(os.path.expanduser("~"), "Code", "omega-engine"),
         "command": "ai agent --resume 3f2a", "started": "2026-12-05 22:10:00", "model": "gemma4",
         "session": "3f2a9c1e-1111-2222-3333-444455556666", "activity": "[3/20] coder: Implement the parser"}
SERVER = {"pid": "100", "mode": "server", "cwd": "/", "command": "ai server", "started": "2026-12-04 18:40:00",
          "model": "default", "activity": "busy: 3 chats", "endpoint": "http://127.0.0.1:9999"}


@pytest.mark.parametrize("argv", [["ps"], ["sessions", "running"]])
def test_both_forms_list_the_running_instances(argv):
    _, args = parse_args(argv, warn=False)
    assert args.list_running is True and args.ps_json is False


@pytest.mark.parametrize("argv", [["ps", "--json"], ["sessions", "running", "--json"]])
def test_json_option(argv):
    _, args = parse_args(argv, warn=False)
    assert args.list_running is True and args.ps_json is True


def test_list_running_is_off_by_default():
    _, args = parse_args([], warn=False)
    assert args.list_running is False


@pytest.mark.parametrize("started, expected", [
    ("2026-12-05 22:29:30", "30s"),
    ("2026-12-05 22:10:00", "20m"),
    ("2026-12-05 19:18:00", "3h12m"),
    ("2026-12-03 18:00:00", "2d4h"),
    ("2026-12-05 22:31:00", "0s"),   # clock skew: never negative
    ("", "?"),
    ("yesterday", "?"),
])
def test_format_uptime(started, expected):
    assert ps.format_uptime(started, NOW) == expected


def test_table_shows_folder_uptime_model_activity_and_the_detail_line():
    out = ps.render_table([SERVER, AGENT], width=140, color=False, now=NOW)
    lines = out.splitlines()
    assert lines[0].split() == list(ps.COLUMNS)
    assert lines[1].split()[:5] == ["100", "server", "http://127.0.0.1:9999", "1d3h", "default"]
    assert "busy: 3 chats" in lines[1]
    assert lines[2].strip() == "ai server"
    assert os.path.join("~", "Code", "omega-engine") in lines[3] and "20m" in lines[3] and "[3/20] coder" in lines[3]
    assert lines[4].strip() == "ai agent --resume 3f2a  · session 3f2a9c1e"


def test_table_fits_a_narrow_terminal():
    inst = dict(AGENT, activity="x" * 300, cwd="/very/long/path/" + "deep/" * 20 + "project")
    out = ps.render_table([inst], width=100, color=False, now=NOW)
    for line in out.splitlines():
        assert len(line) <= 100, line
    assert "project" in out          # a long folder keeps its end
    assert "…" in out


def test_table_handles_an_entry_with_missing_fields():
    out = ps.render_table([{"pid": "7"}], width=100, color=False, now=NOW)
    assert out.splitlines()[1].split() == ["7", "?", "-", "?", "-", "-"]


def test_table_colors_only_when_asked():
    assert "\x1b[" not in ps.render_table([AGENT], color=False, now=NOW)
    assert "\x1b[" in ps.render_table([AGENT], color=True, now=NOW)


def _register(tmp_path, pid, state):
    path = tmp_path / f"{pid}.pid"
    path.write_text(ProcessManager.serialize(dict(state, pid=str(pid))))
    return path


def _run(monkeypatch, tmp_path, capsys, **flags):
    monkeypatch.setattr("ai.services.directory_manager.DirectoryManager.get_pid_directory",
                        lambda self: str(tmp_path))
    args = SimpleNamespace(**{"list_running": True, "ps_json": False, **flags})
    with pytest.raises(SystemExit) as exit_info:
        ps.list_running(None, args, None)
    assert exit_info.value.code == 0
    return capsys.readouterr().out


def test_handler_lists_others_but_not_itself(monkeypatch, tmp_path, capsys):
    other = os.getppid()   # a live process that isn't us
    _register(tmp_path, other, dict(AGENT, pid=str(other)))
    _register(tmp_path, os.getpid(), {"mode": "maintenance", "command": "ai ps"})
    out = ANSI.sub("", _run(monkeypatch, tmp_path, capsys))
    assert str(other) in out and "omega-engine" in out
    assert "ai ps" not in out


def test_handler_json_has_every_field(monkeypatch, tmp_path, capsys):
    other = os.getppid()
    _register(tmp_path, other, dict(AGENT, pid=str(other)))
    data = json.loads(_run(monkeypatch, tmp_path, capsys, ps_json=True))
    assert data == [dict(AGENT, pid=str(other))]


def test_handler_with_nothing_running(monkeypatch, tmp_path, capsys):
    assert "No JARVIS instances running" in _run(monkeypatch, tmp_path, capsys)


def test_handler_does_nothing_when_not_asked():
    assert ps.list_running(None, SimpleNamespace(list_running=False), None) is None


@pytest.mark.skipif(not os.path.isdir("/proc/self"), reason="needs /proc")
def test_an_older_instance_without_cwd_gets_it_from_the_os(monkeypatch, tmp_path, capsys):
    other = os.getppid()
    _register(tmp_path, other, {"mode": "chat"})
    data = json.loads(_run(monkeypatch, tmp_path, capsys, ps_json=True))
    assert data[0]["cwd"] == os.readlink(f"/proc/{other}/cwd")


# --- what each instance records -------------------------------------------------------

@pytest.mark.parametrize("argv, mode", [
    ([], "chat"),
    (["agent"], "agent"),
    (["agent", "--resume", "abc"], "agent"),
    (["knowledge", "build"], "knowledge"),
    (["knowledge", "build", "src", "--ext", "ts"], "knowledge"),
    (["knowledge", "list"], "maintenance"),
    (["ps"], "maintenance"),
    (["sessions", "list"], "maintenance"),
    (["server"], "server"),
])
def test_instance_mode(argv, mode):
    _, args = parse_args(argv, warn=False)
    assert _instance_mode(args, MAINTENANCE) == mode


def test_instance_command_quotes_arguments():
    assert _instance_command(["agent", "-m", "fix the bug"]) == "ai agent -m 'fix the bug'"
    assert _instance_command([]) == "ai"


def test_new_fields_are_saved_in_order():
    text = ProcessManager.serialize({"activity": "ready", "session": "s1", "cwd": "/p", "pid": "1",
                                     "command": "ai agent"})
    assert [line.split(":")[0] for line in text.splitlines()] == ["pid", "cwd", "command", "session", "activity"]


def test_get_state(monkeypatch):
    monkeypatch.setattr(ProcessManager, "_state", {"mode": "agent"})
    assert ProcessManager.get_state("mode") == "agent"
    assert ProcessManager.get_state("session") == ""
    assert ProcessManager.get_state("session", "-") == "-"


def _step(left):
    from ai.services.progress_eta import Step
    return Step(seconds=10, waited=0, elapsed=60, done=3, total=12, left=left)


@pytest.mark.parametrize("event, left, expected", [
    ({"event": "start", "file": "src/a.ts", "kind": "docs", "index": 3, "total": 12}, None,
     "[3/12] docs src/a.ts"),
    ({"event": "start", "file": "src/a.ts", "kind": "docs", "index": 3, "total": 12}, 384,
     "[3/12] docs src/a.ts · ~6m24s left"),
    ({"event": "done", "file": "a.ts", "kind": "symbols", "index": 12, "total": 12}, 0,
     "[12/12] symbols a.ts"),
    ({"event": "failed", "file": "a.ts", "kind": "docs", "index": 1, "total": 2}, None,
     "[1/2] docs a.ts (failed)"),
])
def test_knowledge_activity_line(event, left, expected):
    step = _step(left) if left is not None else None
    assert view.render_activity(event, step) == expected


class TestWaiting:
    def test_client_waiting_for_the_server(self):
        from ai.cli.ps import activity_text
        inst = {"mode": "knowledge", "activity": "[2/9] docs a.py", "waiting": "server"}
        assert activity_text(inst) == "waiting for server · [2/9] docs a.py"

    def test_waiting_without_a_useful_activity(self):
        from ai.cli.ps import activity_text
        assert activity_text({"mode": "chat", "activity": "ready", "waiting": "server"}) == "waiting for server"

    def test_not_waiting_or_server(self):
        from ai.cli.ps import activity_text
        assert activity_text({"mode": "chat", "activity": "responding", "waiting": ""}) == "responding"
        assert activity_text({"mode": "server", "activity": "busy: 1 generating", "waiting": "server"}) == "busy: 1 generating"
