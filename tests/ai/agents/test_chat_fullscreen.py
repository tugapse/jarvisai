"""
Full-screen chat UI: alternate screen, output capture, scrollable transcript, animated header,
approval panel, and the agent chat running full screen (headless).
"""

import asyncio
import io
import os
import sys
import time
from unittest.mock import MagicMock

import pytest

from ai.agents import agent_orchestrator as orch_mod
from ai.agents.agent_io import PERMISSION_ALWAYS, PERMISSION_NO, PERMISSION_YES
from ai.agents.chat_ui import renderer as R
from ai.agents.chat_ui import header as H
from ai.agents.chat_ui.screen import (ENTER_ALT_SCREEN, LEAVE_ALT_SCREEN, KeepScreenOutput, LineWriter,
                                      alt_screen, capture_output, fullscreen_setting)
from ai.agents.chat_ui.transcript import Transcript, TranscriptControl, wrap_fragments
from ai.agents.session_manager import AgentSessionManager
from ai.config import ProgramSetting

from test_agent_chat import inbox_messages, make_orchestrator  # noqa: E402  (same folder)


def plain(text: str) -> str:
    return R._ANSI_RE.sub("", text)


# ---------------------------------------------------------------- screen

class TestAltScreen:
    def test_enters_and_restores(self):
        out = io.StringIO()
        with alt_screen(out):
            out.write("inside")
        text = out.getvalue()
        assert text.startswith(ENTER_ALT_SCREEN)
        assert text.endswith(LEAVE_ALT_SCREEN)
        assert text.index("inside") < text.index(LEAVE_ALT_SCREEN)

    def test_restores_on_error(self):
        out = io.StringIO()
        with pytest.raises(RuntimeError):
            with alt_screen(out):
                raise RuntimeError("boom")
        assert out.getvalue().endswith(LEAVE_ALT_SCREEN)

    def test_disabled_writes_nothing(self):
        out = io.StringIO()
        with alt_screen(out, enabled=False):
            pass
        assert out.getvalue() == ""

    def test_setting(self):
        config = MagicMock()
        for value, expected in [(None, True), (True, True), (False, False), ("false", False), ("off", False), ("true", True)]:
            config.get.return_value = value
            assert fullscreen_setting(config) is expected, value
        assert fullscreen_setting(None) is True

    def test_keep_screen_output_ignores_screen_switches(self):
        inner = MagicMock()
        out = KeepScreenOutput(inner)
        out.enter_alternate_screen()
        out.quit_alternate_screen()
        out.write("x")
        inner.enter_alternate_screen.assert_not_called()
        inner.quit_alternate_screen.assert_not_called()
        inner.write.assert_called_once_with("x")


class TestCapture:
    def test_line_writer_splits_lines_and_keeps_last_redraw(self):
        lines = []
        w = LineWriter(lines.append)
        w.write("one\ntw")
        w.write("o\nloading 10%\rloading 100%\n")
        w.write("tail")
        assert lines == ["one", "two", "loading 100%"]
        w.close_line()
        assert lines[-1] == "tail"

    def test_print_and_stderr_go_to_callback(self):
        lines = []
        with capture_output(lines.append, native_stderr=False):
            print("hello")
            print("warn", file=sys.stderr)
        assert lines == ["hello", "warn"]

    def test_native_stderr_is_captured_and_restored(self):
        lines = []
        with capture_output(lines.append, native_stderr=True):
            os.write(2, b"from native code\n")
        assert "from native code" in lines

    def test_disabled_keeps_streams(self):
        before = sys.stdout
        with capture_output(lambda line: None, enabled=False):
            assert sys.stdout is before


# Runs in a console of its own: swaps descriptors 1 and 2 as llama.cpp's quiet load does and checks
# the handle prompt_toolkit draws with after each swap: [still a console, owned by a descriptor].
CONSOLE_CHILD = r"""
import json, msvcrt, os, sys
from ai.agents.chat_ui.screen import pin_console_output
pin_console_output()
from prompt_toolkit.application.current import get_app_session
output = get_app_session().output
win32 = getattr(output, "win32_output", output)
kept = win32.hconsole.value
rounds = []
for _ in range(8):
    saved_out, saved_err = os.dup(1), os.dup(2)
    null = open(os.devnull, "w")
    os.dup2(null.fileno(), 1)
    os.dup2(null.fileno(), 2)
    os.dup2(saved_out, 1)
    os.dup2(saved_err, 2)
    os.close(saved_out)
    os.close(saved_err)
    null.close()
    try:
        win32.get_win32_screen_buffer_info()
        valid = True
    except Exception:
        valid = False
    rounds.append([valid, kept in (msvcrt.get_osfhandle(1), msvcrt.get_osfhandle(2))])
with open(sys.argv[1], "w") as f:
    json.dump(rounds, f)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console handles")
def test_console_handle_survives_quiet_model_loads(tmp_path):
    """Windows: dup2 on fd 1 closes its handle, so prompt_toolkit must draw with one no fd owns."""
    import json
    import subprocess
    from pathlib import Path

    result = tmp_path / "rounds.json"
    hidden = subprocess.STARTUPINFO()
    hidden.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    hidden.wShowWindow = 0  # SW_HIDE
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[3] / "src")}
    child = subprocess.run([sys.executable, "-c", CONSOLE_CHILD, str(result)], env=env, timeout=120,
                           creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)

    assert child.returncode == 0
    assert json.loads(result.read_text()) == [[True, False]] * 8


# ---------------------------------------------------------------- transcript

def row_text(row):
    return "".join(text for _, text in row)


class TestTranscript:
    def test_wrap_counts_cells(self):
        rows = wrap_fragments([("", "abcdef")], 4)
        assert [row_text(r) for r in rows] == ["abcd", "ef"]
        wide = wrap_fragments([("", "日本語")], 4)  # 2 cells each
        assert [row_text(r) for r in wide] == ["日本", "語"]

    def test_ansi_colors_survive_wrapping(self):
        t = Transcript()
        t.append(f"{R.RED}red text{R.RESET}")
        rows, _ = t.visible(4, 5)
        assert all("38;5;167" in style or "#" in style or style for style, _ in rows[0])

    def test_follows_the_end(self):
        t = Transcript()
        for i in range(30):
            t.append(f"line {i}")
        rows, below = t.visible(20, 5)
        assert [row_text(r) for r in rows] == [f"line {i}" for i in range(25, 30)]
        assert below == 0

    def test_scrolled_view_stays_put_when_output_arrives(self):
        t = Transcript()
        for i in range(30):
            t.append(f"line {i}")
        t.visible(20, 5)
        t.scroll(-10)
        rows, below = t.visible(20, 5)
        first = row_text(rows[0])
        t.append("new 1\nnew 2")
        rows, below_after = t.visible(20, 5)
        assert row_text(rows[0]) == first
        assert below_after == below + 2

    def test_scrolling_back_down_follows_again(self):
        t = Transcript()
        for i in range(30):
            t.append(f"line {i}")
        t.visible(20, 5)
        t.page(-1)
        assert not t.following
        t.page(1)
        t.page(1)
        assert t.following
        t.to_start()
        rows, _ = t.visible(20, 5)
        assert row_text(rows[0]) == "line 0"
        t.to_end()
        assert t.following

    def test_control_marks_lines_below(self):
        t = Transcript()
        for i in range(30):
            t.append(f"line {i}")
        control = TranscriptControl(t)
        control.create_content(40, 5)
        t.scroll(-10)
        content = control.create_content(40, 5)
        last = row_text(content.get_line(4))
        assert "more lines" in last

    def test_keeps_at_most_max_lines(self):
        t = Transcript(max_lines=10)
        for i in range(25):
            t.append(f"line {i}")
        assert t.lines[0] == "line 15" and len(t.lines) == 10


# ---------------------------------------------------------------- header

class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


class TestHeader:
    def _header(self, hour=9):
        from datetime import datetime
        clock = Clock()
        return H.Header("agent", clock=clock, now=lambda: datetime(2026, 1, 1, hour), seed=1), clock

    def test_greeting_by_time_of_day(self):
        assert H.greeting_for(8).startswith("Good morning")
        assert H.greeting_for(15).startswith("Good afternoon")
        assert H.greeting_for(23).startswith("Good evening")
        header, _ = self._header(hour=9)
        mood, message = header.mood_and_message(H.HeaderStatus())
        assert mood == H.IDLE and message.startswith("Good morning")

    def test_tips_rotate_when_idle(self):
        header, clock = self._header()
        clock.t += H.GREETING_SECONDS + 1
        _, first = header.mood_and_message(H.HeaderStatus())
        clock.t += H.TIP_SECONDS
        _, second = header.mood_and_message(H.HeaderStatus())
        assert first.startswith("Tip:") and second.startswith("Tip:") and first != second

    def test_messages_follow_the_state(self):
        header, clock = self._header()
        assert header.mood_and_message(H.HeaderStatus(busy=True, phase="thinking")) == (H.BUSY, "Thinking…")
        assert header.mood_and_message(H.HeaderStatus(busy=True, phase="running read_file"))[1] == "Running read_file…"
        mood, message = header.mood_and_message(H.HeaderStatus(busy=True, permission_tool="execute_command"))
        assert mood == H.PERMISSION and "execute_command" in message
        assert header.mood_and_message(H.HeaderStatus(loading="qwen"))[1] == "Loading qwen…"
        done = H.HeaderStatus(turn_reason="done", turn_ended=clock.t, turn_elapsed=42, turn_steps=3)
        mood, message = header.mood_and_message(done)
        assert mood == H.DONE and "42s" in message and "3 steps" in message
        assert header.mood_and_message(H.HeaderStatus(turn_reason="error", turn_ended=clock.t))[0] == H.ERROR
        clock.t += H.DONE_SECONDS + 1
        assert header.mood_and_message(done) == (H.IDLE, "Anything else?")

    def test_robot_reacts(self):
        assert "? ?" in H.robot_face(H.PERMISSION, 0)[1]
        assert "× ×" in H.robot_face(H.ERROR, 0)[1]
        assert "^ ^" in H.robot_face(H.DONE, 0)[1]
        assert H.robot_face(H.IDLE, 0.05)[1] == " ─ ─ "        # blink
        assert H.robot_face(H.IDLE, 1.0)[1] == " ◉ ◉ "
        busy = {H.robot_face(H.BUSY, t / 10)[1] for t in range(20)}
        assert len(busy) > 1                                    # eyes move

    def test_full_header_fits_the_width(self):
        header, clock = self._header()
        info = [("model", "gemma"), ("pipeline", "default"), ("session", "abcd1234"), ("cwd", "/x/" * 50)]
        for width in (60, 100, 160):
            text = header.render(width, 40, info, H.HeaderStatus())
            lines = text.split("\n")
            assert len(lines) == H.FULL_HEIGHT
            assert all(R.visible_len(line) == width for line in lines), width
        assert "gemma" in plain(text) and "JARVIS" in plain(text)

    def test_typewriter_reveals_the_message(self):
        header, clock = self._header()
        info = [("model", "m")]
        assert "Good morning" not in plain(header.render(100, 40, info, H.HeaderStatus()))
        clock.t += 5
        assert "Good morning" in plain(header.render(100, 40, info, H.HeaderStatus()))

    def test_still_frame_shows_the_whole_message(self):
        header, _ = self._header()
        assert "Good morning" in plain(header.render(100, 40, [("model", "m")], H.HeaderStatus(), animate=False))

    def test_compact_header_on_short_terminals(self):
        header, clock = self._header()
        assert header.height(15) == H.COMPACT_HEIGHT
        clock.t += 5
        text = header.render(100, 15, [("model", "m"), ("pipeline", "p")], H.HeaderStatus())
        assert "\n" not in text and "JARVIS" in plain(text)


# ---------------------------------------------------------------- approval panel

class TestPermissionPanel:
    def test_panel_shows_tool_preview_and_buttons(self):
        text = R.render_permission_panel("execute_command", {"command": "ls -la"}, width=80)
        flat = plain(text)
        assert "Permission required" in flat and "execute_command" in flat and "ls -la" in flat
        assert "Allow" in flat and "Deny" in flat
        assert all(R.visible_len(line) == 80 for line in text.split("\n"))

    def test_always_offered_only_with_a_scope(self, tmp_path):
        choices = [c for _, _, c in R.permission_choices("write_file", {"path": str(tmp_path / "a.txt"), "content": "x"})]
        assert choices[0] == PERMISSION_YES and choices[-1] == PERMISSION_NO
        from ai.agents.tool_preview import always_scope
        chained = {"command": "ls && rm x"}
        offered = PERMISSION_ALWAYS in [c for _, _, c in R.permission_choices("execute_command", chained)]
        assert offered == bool(always_scope("execute_command", chained))

    def test_selected_button_is_highlighted(self):
        first = R.render_permission_panel("execute_command", {"command": "ls"}, width=80, selected=0)
        last = R.render_permission_panel("execute_command", {"command": "ls"}, width=80, selected=1)
        assert first != last and "\033[7m" in first

    def test_long_preview_lines_are_cut(self):
        text = R.render_permission_panel("execute_command", {"command": "echo " + "x" * 300}, width=60)
        assert all(R.visible_len(line) == 60 for line in text.split("\n"))


# ---------------------------------------------------------------- app, full screen (headless)

@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(AgentSessionManager, "_get_agents_storage_root", staticmethod(lambda: str(tmp_path / "agents")))
    monkeypatch.setattr(orch_mod.MCPBridge, "load_from_config", lambda self, path: None)
    monkeypatch.chdir(tmp_path)
    yield


class TestFullScreenApp:
    def _run(self, monkeypatch, responses, steps):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        import ai.agents.agent as agent_mod
        from ai.agents.chat_ui import app as app_mod

        built = {}

        def fake_build(prog, pipeline, io=None, directory_manager=None):
            orch, conn, reg = make_orchestrator(responses, io=io)
            built.update(orch=orch, conn=conn, reg=reg)
            return orch

        monkeypatch.setattr(agent_mod, "build_orchestrator", fake_build)
        monkeypatch.setattr(orch_mod, "get_hil_tools", lambda: ["execute_command"])
        screen = io.StringIO()
        printed = []
        monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(" ".join(str(x) for x in a)))

        async def scenario(chat, pipe):
            run = asyncio.ensure_future(chat.run_async())
            for wait_for, keys in steps:
                for _ in range(250):
                    if wait_for(chat):
                        break
                    await asyncio.sleep(0.02)
                await asyncio.sleep(0.1)
                pipe.send_text(keys)
            await asyncio.wait_for(run, timeout=8)

        with create_pipe_input() as pipe:
            with create_app_session(input=pipe, output=DummyOutput()):
                chat = app_mod.AgentChatApp(MagicMock(), history=InMemoryHistory(), fullscreen=True)
                chat.screen_stream = screen
                chat.capture_native_stderr = False
                asyncio.run(scenario(chat, pipe))
        return chat, built, screen.getvalue(), "\n".join(printed)

    def test_conversation_goes_to_transcript_and_screen_is_restored(self, monkeypatch):
        chat, built, screen, printed = self._run(
            monkeypatch,
            [{"response_to_user": "Hi there", "action": {"agent_target": "STOP"}}],
            [(lambda c: True, "hello agent\r"), (lambda c: not c.state.busy and c._turn_reason, "\x04")],
        )
        text = plain("\n".join(chat.transcript.lines))
        assert "hello agent" in text and "Hi there" in text and "Done" in text
        assert screen.startswith(ENTER_ALT_SCREEN) and screen.endswith(LEAVE_ALT_SCREEN)
        # After the alternate screen closes: the last answer and the resume hint.
        assert "Hi there" in plain(printed) and "Resume with" in plain(printed)
        assert inbox_messages(built["conn"].requests[0]) == ["hello agent"]

    def test_approval_panel_enter_allows(self, monkeypatch):
        chat, built, _, _ = self._run(
            monkeypatch,
            [{"action": {"tool_name": "execute_command", "tool_parameters": {"command": "ls"}}},
             {"response_to_user": "listed", "action": {"agent_target": "STOP"}}],
            [(lambda c: True, "list files\r"),
             (lambda c: c.permission is not None, ""),          # let the grace period pass
             (lambda c: time.sleep(0.5) or True, "\r"),           # enter: the highlighted "Allow"
             (lambda c: not c.state.busy and c._turn_reason, "\x04")],
        )
        assert built["reg"].executed == [("execute_command", {"command": "ls"})]

    def test_approval_panel_right_then_enter_denies(self, monkeypatch):
        chat, built, _, _ = self._run(
            monkeypatch,
            [{"action": {"tool_name": "execute_command", "tool_parameters": {"command": "rm -rf x"}}},
             {"response_to_user": "ok", "action": {"agent_target": "STOP"}}],
            [(lambda c: True, "remove it\r"),
             (lambda c: c.permission is not None, ""),
             (lambda c: time.sleep(0.5) or True, "\x1b[C\x1b[C\x1b[C\r"),  # → to Deny (last), enter
             (lambda c: not c.state.busy and c._turn_reason, "\x04")],
        )
        assert built["reg"].executed == []

    def test_keys_right_after_the_panel_opens_do_not_approve(self, monkeypatch):
        from ai.agents.chat_ui import app as app_mod
        chat = MagicMock()
        chat._permission_shown = time.monotonic()
        future = MagicMock()
        future.done.return_value = False
        chat._permission_future = future
        app_mod.AgentChatApp._answer_permission(chat, PERMISSION_YES)
        future.set_result.assert_not_called()
        app_mod.AgentChatApp._answer_permission(chat, PERMISSION_NO)
        future.set_result.assert_called_once_with(PERMISSION_NO)


# ---------------------------------------------------------------- pipeline shortcuts

class TestPipelineShortcuts:
    def _dirs(self, tmp_path, system=None, user=None):
        import json as _json
        sys_dir, user_dir = tmp_path / "system", tmp_path / "user"
        sys_dir.mkdir(); user_dir.mkdir()
        for folder, files in ((sys_dir, system or {}), (user_dir, user or {})):
            for name, data in files.items():
                (folder / f"{name}.json").write_text(data if isinstance(data, str) else _json.dumps(data))
        dm = MagicMock()
        dm.get_system_pipelines_directory.return_value = str(sys_dir)
        dm.get_user_pipelines_directory.return_value = str(user_dir)
        return dm

    def test_pipelines_with_command_get_a_shortcut(self, tmp_path):
        from ai.agents.chat_ui.commands import pipeline_shortcuts
        dm = self._dirs(tmp_path, system={
            "knowledge": {"command": "/knowledge", "description": "Ask the librarian."},
            "plan": {"command": "plan", "description": "Plan things."},   # slash added
            "default": {"description": "No shortcut."},
            "broken": "{not json",
        })
        shortcuts = pipeline_shortcuts(dm)
        assert set(shortcuts) == {"/knowledge", "/plan"}
        assert shortcuts["/knowledge"].help == "Ask the librarian."

    def test_user_file_overrides_key_by_key(self, tmp_path):
        from ai.agents.chat_ui.commands import pipeline_shortcuts
        dm = self._dirs(tmp_path,
                        system={"knowledge": {"command": "/knowledge", "description": "System text."},
                                "plan": {"command": "/plan", "description": "Plan."}},
                        user={"knowledge": {"description": "My text."},    # keeps the system command
                              "plan": {"command": ""},                     # removes the shortcut
                              "mine": {"command": "/mine"}})               # no description
        shortcuts = pipeline_shortcuts(dm)
        assert set(shortcuts) == {"/knowledge", "/mine"}
        assert shortcuts["/knowledge"].help == "My text."
        assert "mine" in shortcuts["/mine"].help

    def test_builtin_commands_and_bad_names_are_never_replaced(self, tmp_path):
        from ai.agents.chat_ui.commands import COMMANDS, pipeline_shortcuts
        dm = self._dirs(tmp_path, system={"evil": {"command": "/help"}, "spaces": {"command": "/two words"}})
        assert pipeline_shortcuts(dm) == {}
        assert COMMANDS["/help"].handler.__name__ == "_help"

    def test_shortcut_switches_pipeline_and_sends_the_rest(self, tmp_path):
        from ai.agents.chat_ui.commands import pipeline_shortcuts
        dm = self._dirs(tmp_path, system={"plan": {"command": "/plan", "description": "Plan."}})
        app = MagicMock()
        app.session_id = "12345678-x"
        pipeline_shortcuts(dm)["/plan"].handler(app, "")
        app.switch_pipeline.assert_called_once_with("plan")
        app.submit.assert_not_called()
        pipeline_shortcuts(dm)["/plan"].handler(app, "  a new cache layer ")
        app.submit.assert_called_once_with("a new cache layer")

    def test_failed_switch_does_not_send(self, tmp_path):
        from ai.agents.chat_ui.commands import pipeline_shortcuts
        dm = self._dirs(tmp_path, system={"plan": {"command": "/plan"}})
        app = MagicMock()
        app.switch_pipeline.side_effect = ValueError("missing prompt")
        pipeline_shortcuts(dm)["/plan"].handler(app, "idea")
        app.submit.assert_not_called()
        assert "Could not load" in plain(app.write.call_args[0][0])

    def test_help_and_completion_list_shortcuts(self, tmp_path):
        from prompt_toolkit.document import Document
        from ai.agents.chat_ui.app import AgentChatCompleter
        from ai.agents.chat_ui.commands import COMMANDS, pipeline_shortcuts
        dm = self._dirs(tmp_path, system={"plan": {"command": "/plan", "description": "Plan things."}})
        commands = {**COMMANDS, **pipeline_shortcuts(dm)}
        found = list(AgentChatCompleter(commands).get_completions(Document("/pl"), MagicMock()))
        assert [c.text for c in found] == ["/plan"]
        app = MagicMock()
        app.commands = commands
        COMMANDS["/help"].handler(app, "")
        text = plain(app.write.call_args[0][0])
        assert "Pipelines" in text and "/plan" in text and "Plan things." in text

    def test_shipped_pipelines_declare_knowledge_and_plan(self):
        import json as _json
        from pathlib import Path
        root = Path(__file__).resolve().parents[3] / "assets" / "templates" / "system"
        knowledge = _json.loads((root / "pipelines" / "knowledge.json").read_text())
        plan = _json.loads((root / "pipelines" / "plan.json").read_text())
        assert knowledge["command"] == "/knowledge" and plan["command"] == "/plan"
        assert (root / "system-prompt" / plan["agents"]["PLANNER"]["prompt_file"]).is_file()
        tools = plan["agents"]["PLANNER"]["tools"]
        assert not {"write_file", "patch_file", "delete_file", "execute_command"} & set(tools)
