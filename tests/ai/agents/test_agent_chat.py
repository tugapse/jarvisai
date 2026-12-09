"""
Tests for the agent I/O abstraction, multi-turn orchestration and the
prompt_toolkit agent chat UI.
"""

import asyncio
import os
import threading
import time
from unittest.mock import MagicMock

import pytest

from ai.agents import agent_orchestrator as orch_mod
from ai.agents.agent_io import AgentEvent, AgentEventType, AgentIO, ConsoleIO, PERMISSION_NO, PERMISSION_YES
from ai.agents.agent_orchestrator import AgentOrchestrator
from ai.agents.session_manager import AgentSessionManager
from ai.agents.chat_ui import renderer as R
from ai.agents.chat_ui.bridge import ChatIO
from ai.config import ProgramConfig, ProgramSetting


# ---------------------------------------------------------------- fakes

class FakeLLM:
    model_name = "fake-model"

    def __init__(self):
        self.stop_generation_event = threading.Event()
        self.request_shutdown = MagicMock()


class FakeConnector:
    """Scripted connector. A response may be a callable(payload) -> dict."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.llm = FakeLLM()
        self.on_token = None

    def send_request(self, payload, prompt_file_path, agent_config, response_format="xml"):
        self.requests.append({"payload": payload, "config": agent_config})
        if not self.responses:
            return {"action": {"agent_target": "STOP"}}
        resp = self.responses.pop(0)
        return resp(payload) if callable(resp) else resp

    def get_context_limit(self):
        return 8192

    def get_max_tokens(self):
        return 1024


class FakeRegistry:
    def __init__(self):
        self.executed = []

    def get_tool_info(self, name):
        return f"info {name}"

    def execute_tool(self, name, params):
        self.executed.append((name, params))
        return {"status": "SUCCESS", "result": f"did {name}"}

    def get_all_tools(self):
        return {}


class RecordingIO(AgentIO):
    def __init__(self, blocking=False, permission=PERMISSION_YES):
        self.blocking_user_input = blocking
        self.events = []
        self.permission = permission
        self.permission_requests = []

    def emit(self, event):
        self.events.append(event)

    def request_permission(self, tool, params):
        self.permission_requests.append((tool, params))
        return self.permission

    def types(self):
        return [e.type for e in self.events]


PIPELINE = {
    "entry_point": "MASTER",
    "max_iterations": 10,
    "agents": {
        "MASTER": {
            "role": "management",
            "tools": ["read_file", "execute_command"],
            "allowed_targets": ["MASTER", "USER", "STOP"],
            "prompt_file_path": "master.md",
        }
    },
}


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(AgentSessionManager, "_get_agents_storage_root", staticmethod(lambda: str(tmp_path / "agents")))
    monkeypatch.setattr(orch_mod.MCPBridge, "load_from_config", lambda self, path: None)
    monkeypatch.chdir(tmp_path)
    yield


def make_orchestrator(responses, io=None, pipeline=None):
    import copy
    connector = FakeConnector(responses)
    registry = FakeRegistry()
    orchestrator = AgentOrchestrator(
        llm_connector=connector,
        tool_registry=registry,
        pipeline_config=copy.deepcopy(pipeline or PIPELINE),
        module_registry=MagicMock(),
        io=io or RecordingIO(),
    )
    return orchestrator, connector, registry


def inbox_messages(request):
    return [m.get("message") for m in request["payload"]["messages_received"]]


# ---------------------------------------------------------------- orchestrator

class TestMultiTurnOrchestrator:
    def test_done_result_and_last_message(self):
        orch, conn, _ = make_orchestrator([
            {"response_to_user": "Hello!", "action": {"agent_target": "STOP"}},
        ])
        result = orch.run_loop("hi", "s1")
        assert result.reason == "done"
        assert result.message == "Hello!"
        assert result.iterations == 1

    def test_resumed_session_receives_new_message(self):
        orch, conn, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        orch.run_loop("first question", "s-resume")

        # A brand-new orchestrator (e.g. a new CLI process) resuming the session.
        orch2, conn2, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        orch2.run_loop("follow-up question", "s-resume")

        assert "follow-up question" in inbox_messages(conn2.requests[0])
        history = [m.get("message") for m in conn2.requests[0]["payload"]["conversation_history"]]
        assert "first question" in history

    def test_same_orchestrator_multi_turn(self):
        orch, conn, _ = make_orchestrator([
            {"action": {"agent_target": "STOP"}},
            {"action": {"agent_target": "STOP"}},
        ])
        orch.run_loop("turn one", "s-multi")
        orch.run_loop("turn two", "s-multi")
        assert inbox_messages(conn.requests[1]) == ["turn two"]
        assert conn.requests[1]["payload"]["objective"] == "turn two"

    def test_session_keeps_original_request(self):
        orch, _, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}] * 2)
        orch.run_loop("original", "s-orig")
        orch.run_loop("second", "s-orig")
        state = AgentSessionManager("s-orig").get_session()
        assert state["user_request"] == "original"
        assert state["last_user_message"] == "second"

    def test_new_session_resets_memory(self):
        orch, conn, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}] * 2)
        orch.run_loop("secret A", "sA")
        orch.run_loop("question B", "sB")
        history = [m.get("message") for m in conn.requests[1]["payload"]["conversation_history"]]
        assert "secret A" not in history

    def test_user_target_non_blocking_ends_turn(self):
        io = RecordingIO(blocking=False)
        orch, conn, _ = make_orchestrator([
            {"action": {"agent_target": "USER", "message_to_target": "Which file?"}},
            {"action": {"agent_target": "STOP"}},
        ], io=io)

        result = orch.run_loop("fix the bug", "s-q")
        assert result.reason == "awaiting_user"
        assert result.message == "Which file?"
        assert len(conn.requests) == 1
        assert AgentEventType.QUESTION in io.types()

        result2 = orch.run_loop("main.py", "s-q")
        assert result2.reason == "done"
        assert "main.py" in inbox_messages(conn.requests[1])

    def test_user_target_blocking_uses_io(self):
        io = RecordingIO(blocking=True)
        io.request_user_input = MagicMock(return_value="the answer")
        orch, conn, _ = make_orchestrator([
            {"action": {"agent_target": "USER", "message_to_target": "Q?"}},
            {"action": {"agent_target": "STOP"}},
        ], io=io)
        result = orch.run_loop("go", "s-b")
        assert result.reason == "done"
        io.request_user_input.assert_called_once()
        assert "the answer" in inbox_messages(conn.requests[1])

    def test_cancel_during_request(self):
        orch, conn, _ = make_orchestrator([])

        def cancel_during(payload):
            orch.cancel()
            return {"action": {"tool_name": "read_file", "tool_parameters": {"path": "x"}}}
        conn.responses = [cancel_during]
        result = orch.run_loop("go", "s-c")
        assert result.reason == "cancelled"
        assert len(conn.requests) == 1

    def test_cancel_does_not_unload_model(self):
        orch, conn, _ = make_orchestrator([])
        orch.cancel()
        assert conn.llm.stop_generation_event.is_set()
        conn.llm.request_shutdown.assert_not_called()

    def test_tool_events_and_execution(self):
        io = RecordingIO()
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "read_file", "tool_parameters": {"path": "a.py"}}},
            {"action": {"agent_target": "STOP"}},
        ], io=io)
        orch.run_loop("read a.py", "s-t")
        assert reg.executed == [("read_file", {"path": "a.py"})]
        calls = [e for e in io.events if e.type == AgentEventType.TOOL_CALL]
        results = [e for e in io.events if e.type == AgentEventType.TOOL_RESULT]
        assert calls[0].data["tool"] == "read_file"
        assert results[0].data["result"]["status"] == "SUCCESS"

    def test_gated_tool_denied(self):
        io = RecordingIO(permission=PERMISSION_NO)
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "execute_command", "tool_parameters": {"command": "rm -rf /"}}},
            {"action": {"agent_target": "STOP"}},
        ], io=io)
        orch.run_loop("clean up", "s-g")
        assert reg.executed == []
        assert io.permission_requests[0][0] == "execute_command"
        denied = [e for e in io.events if e.type == AgentEventType.TOOL_RESULT]
        assert denied[0].data["result"]["status"] == "DENIED"

    def test_mcp_tools_do_not_mutate_pipeline(self):
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "my_mcp", "tool_parameters": {"command": "x"}}},
            {"action": {"tool_name": "read_file", "tool_parameters": {"path": "y"}}},
            {"action": {"agent_target": "STOP"}},
        ])
        orch.mcp_bridge.server_schemas = {"my_mcp": {}}
        orch.run_loop("go", "s-mcp")

        assert orch.agents["MASTER"]["tools"] == ["read_file", "execute_command"]
        # MCP tool authorized on the very first iteration
        assert reg.executed[0][0] == "my_mcp"
        # and listed once per request
        for req in conn.requests:
            assert req["config"]["tools"].count("my_mcp") == 1

    def test_mcp_command_called_as_a_tool_runs_through_its_server(self):
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "browser_find", "tool_parameters": {"text": "login"}}},
            {"action": {"agent_target": "STOP"}},
        ])
        orch.mcp_bridge.server_schemas = {"playwright": {"browser_find": object()}}
        orch.run_loop("go", "s-route")

        assert reg.executed[0] == ("playwright", {"action": "execute", "command": "browser_find",
                                                  "arguments": {"text": "login"}})
        notes = [m["message"] for m in orch.memory.get_agent_memory("MASTER").history
                 if m.get("from") == "SYSTEM" and "message" in m]
        assert any("command of the 'playwright' tool" in n for n in notes)

    def test_unknown_tool_is_still_unauthorized(self):
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "browser_find", "tool_parameters": {}}},
            {"action": {"agent_target": "STOP"}},
        ])
        orch.mcp_bridge.server_schemas = {"playwright": {"browser_click": object()}}
        orch.run_loop("go", "s-unauth")
        assert reg.executed == []

    def test_write_tool_on_read_only_agent_says_to_answer_with_the_file(self):
        orch, conn, reg = make_orchestrator([
            {"action": {"tool_name": "write_file", "tool_parameters": {"path": "t.py", "content": "x"}}},
            {"action": {"agent_target": "STOP"}},
        ])
        orch.run_loop("write tests", "s-ro")
        assert reg.executed == []
        notes = [m["message"] for m in orch.memory.get_agent_memory("MASTER").history
                 if m.get("from") == "SYSTEM" and "message" in m]
        assert any("You cannot change files" in n and "target USER" in n for n in notes)

    def test_stop_signal_equality_not_identity(self):
        orch, conn, _ = make_orchestrator([{"action": {"agent_target": "".join(["ST", "OP"])}}])
        assert orch.run_loop("go", "s-eq").reason == "done"

    def test_resume_after_stop_restarts_at_entry_point(self):
        orch, _, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        orch.run_loop("one", "s-stop")
        orch2, conn2, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        result = orch2.run_loop("two", "s-stop")
        assert result.reason == "done"
        assert len(conn2.requests) == 1

    def test_iteration_budget_is_per_call(self):
        pipeline = dict(PIPELINE, max_iterations=2)
        loop_forever = {"action": {"tool_name": "read_file", "tool_parameters": {"path": "z"}}}
        orch, conn, _ = make_orchestrator([loop_forever] * 2, pipeline=pipeline)
        assert orch.run_loop("go", "s-budget").reason == "max_iterations"
        conn.responses = [{"action": {"agent_target": "STOP"}}]
        assert orch.run_loop("again", "s-budget").reason == "done"


class TestConsoleIO:
    def test_permission_mapping(self, monkeypatch):
        io = ConsoleIO()
        monkeypatch.setattr("ai.agents.agent_io.TerminalUI.auth_request", lambda *a, **k: None)
        for answer, expected in [("y", "y"), ("yes", "y"), ("a", "a"), ("all", "a"), ("n", "n"), ("", "n")]:
            monkeypatch.setattr("builtins.input", lambda *_: answer)
            assert io.request_permission("execute_command", {"command": "ls"}) == expected


# ---------------------------------------------------------------- renderer

class TestRenderer:
    def test_summarize_params(self):
        assert R.summarize_params("execute_command", {"command": "ls -la"}) == "ls -la"
        assert R.summarize_params("read_file", {"path": "a.py"}) == "a.py"
        assert R.summarize_params("x", {}) == ""
        assert len(R.summarize_params("x", {"data": "y" * 500})) <= R.MAX_ARG_LEN

    def test_summarize_result(self):
        assert R.summarize_result({"status": "SUCCESS", "result": "a\nb\nc"}) == (True, "3 lines")
        assert R.summarize_result({"status": "SUCCESS", "result": [1, 2]}) == (True, "2 items")
        ok, text = R.summarize_result({"status": "FAILED", "error": "boom"})
        assert not ok and "boom" in text
        assert R.summarize_result({"status": "SUCCESS"}) == (True, "")
        ok, text = R.summarize_result({"status": "FAILED", "stdout": "", "stderr": "syntax error", "returncode": 2})
        assert not ok and "syntax error" in text
        assert "exit code 2" in R.summarize_result({"status": "FAILED", "stderr": "", "returncode": 2})[1]
        warn_first = "Branches 'master' and 'origin/master' have diverged.\nfatal: no tag message?\nFatal: Tagging failed."
        assert "no tag message" in R.summarize_result({"status": "FAILED", "stderr": warn_first, "returncode": 1})[1]

    def test_render_event_types(self):
        msg = R.render_event(AgentEvent(AgentEventType.MESSAGE, "MASTER", "line1\nline2"))
        assert "line1" in msg and "  line2" in msg
        assert "read_file" in R.render_event(AgentEvent(AgentEventType.TOOL_CALL, data={"tool": "read_file", "params": {"path": "p"}}))
        denied = R.render_event(AgentEvent(AgentEventType.TOOL_RESULT, data={"tool": "execute_command", "result": {"status": "DENIED", "error": "no"}}))
        assert "execute_command" in denied and "DENIED" in denied
        assert R.render_event(AgentEvent(AgentEventType.STATUS, "MASTER", "x")) is None
        assert R.render_event(AgentEvent(AgentEventType.HEADER, text="Pipeline Execution Start", data={"resumed": False})) is None

    def test_live_line(self):
        state = R.LiveState()
        assert R.render_live_line(state, 0) == ""
        state.start_turn()
        state.agent, state.phase, state.iteration, state.max_iterations, state.tokens = "MASTER", "thinking", 2, 10, 1500
        line = R.render_live_line(state, 3)
        assert "MASTER thinking" in line and "step 2/10" in line and "1.5k tok" in line
        state.cancelling = True
        assert "Interrupting" in R.render_live_line(state, 0)

    def test_turn_summary(self):
        state = R.LiveState()
        state.start_turn()
        assert "Done" in R.render_turn_summary("done", state)
        assert "Interrupted" in R.render_turn_summary("cancelled", state)
        assert "waiting for your reply" in R.render_turn_summary("awaiting_user", state).lower()


class TestCompleter:
    def test_ctrl_space_on_empty_prompt_lists_commands(self):
        from prompt_toolkit.completion import CompleteEvent
        from prompt_toolkit.document import Document
        from ai.agents.chat_ui.app import AgentChatCompleter
        from ai.agents.chat_ui.commands import COMMANDS
        completer = AgentChatCompleter(COMMANDS)
        assert list(completer.get_completions(Document(""), CompleteEvent())) == []
        names = [c.text for c in completer.get_completions(Document(""), CompleteEvent(completion_requested=True))]
        assert "/help" in names

    def test_bare_at_lists_current_folder(self, tmp_path, monkeypatch):
        from prompt_toolkit.completion import CompleteEvent
        from prompt_toolkit.document import Document
        from ai.agents.chat_ui.app import AgentChatCompleter
        (tmp_path / "src").mkdir(); (tmp_path / "a.txt").write_text("x"); (tmp_path / ".hidden").write_text("x")
        monkeypatch.chdir(tmp_path)
        texts = [c.text for c in AgentChatCompleter({}).get_completions(Document("look at @"), CompleteEvent())]
        assert texts == ["src/", "a.txt"]

    @pytest.mark.parametrize("typed", ["@src/", "@src\\"])
    def test_either_separator_browses_a_folder(self, tmp_path, monkeypatch, typed):
        from prompt_toolkit.completion import CompleteEvent
        from prompt_toolkit.document import Document
        from ai.agents.chat_ui.app import AgentChatCompleter
        if typed.endswith("\\") and os.sep != "\\":
            pytest.skip("'\\' is a separator only on Windows")
        (tmp_path / "src").mkdir(); (tmp_path / "src" / "main.py").write_text("x")
        monkeypatch.chdir(tmp_path)
        texts = [c.text for c in AgentChatCompleter({}).get_completions(Document(typed), CompleteEvent())]
        assert texts == ["src/main.py"]


class TestTranscriptFormatter:
    def _plain(self, text):
        return R._ANSI_RE.sub("", text or "")

    def test_tool_call_and_result_share_one_line(self):
        f = R.TranscriptFormatter()
        assert f.feed(AgentEvent(AgentEventType.TOOL_CALL, data={"tool": "read_file", "params": {"path": "@ROOT/a.py"}})) is None
        line = self._plain(f.feed(AgentEvent(AgentEventType.TOOL_RESULT, data={"tool": "read_file", "result": {"status": "SUCCESS", "result": "x\ny"}})))
        assert "read_file(a.py) → 2 lines" in line and "\n" not in line and "@ROOT" not in line

    def test_held_call_flushed_by_other_output(self):
        f = R.TranscriptFormatter()
        f.feed(AgentEvent(AgentEventType.TOOL_CALL, data={"tool": "delegate", "params": {}}))
        out = self._plain(f.feed(AgentEvent(AgentEventType.MESSAGE, "SUB", "working", {"narration": True})))
        assert out.index("delegate") < out.index("working")
        assert f.flush() is None

    def test_failure_and_phase_shown_once(self):
        f = R.TranscriptFormatter()
        f.feed(AgentEvent(AgentEventType.TOOL_CALL, data={"tool": "x", "params": {}}))
        assert "boom" in self._plain(f.feed(AgentEvent(AgentEventType.TOOL_RESULT, data={"tool": "x", "result": {"status": "FAILED", "error": "boom"}})))
        assert "Impl" in self._plain(f.status("M", "Step 1", "Impl"))
        assert "Impl" not in self._plain(f.status("M", "Step 2", "Impl"))

    def test_narration_repeating_the_step_is_dropped(self):
        f = R.TranscriptFormatter()
        f.status("M", "Verify the release", "")
        assert f.feed(AgentEvent(AgentEventType.MESSAGE, text="Verify the release...", data={"narration": True})) is None
        assert f.feed(AgentEvent(AgentEventType.MESSAGE, text="Checking tags.", data={"narration": True}))

    def test_narration_vs_answer(self):
        narration = self._plain(R.render_message("doing it", narration=True))
        answer = self._plain(R.render_message("All done"))
        assert narration == "  doing it" and answer.startswith("\n" + R.BULLET)

    def test_user_block_and_banner_fit_width(self):
        block = R.render_user_message("hello " * 30, width=60)
        assert all(R.visible_len(row) == 59 for row in block.strip("\n").split("\n"))
        banner = R.render_banner("gemma4", "default", "f9c078ce-1", "/tmp", width=60)
        assert len({R.visible_len(row) for row in banner.split("\n")[:-1]}) == 1
        wide = R.render_banner("m", "default", "s", "/very/long/" * 20, width=100)
        assert len({R.visible_len(row) for row in wide.split("\n")[:-1]}) == 1 and "◉" in wide


# ---------------------------------------------------------------- bridge

class TestChatIO:
    def test_emit_updates_state_and_writes(self):
        state = R.LiveState()
        out = []
        io = ChatIO(state, out.append, lambda: None)
        io.emit(AgentEvent(AgentEventType.STATUS, "MASTER", "planning", {"iteration": 3, "max_iterations": 9, "context_pressure": 0.4}))
        assert (state.agent, state.task, state.iteration, state.context_pressure) == ("MASTER", "planning", 3, 0.4)
        assert out == []
        io.emit(AgentEvent(AgentEventType.LLM_REQUEST, "MASTER"))
        io.on_token("a"); io.on_token("b")
        assert state.tokens == 2 and state.turn_steps == 1
        io.emit(AgentEvent(AgentEventType.MESSAGE, "MASTER", "hi"))
        assert len(out) == 1 and "hi" in out[0]

    def test_permission_round_trip_and_cancel(self):
        state = R.LiveState()
        loop = asyncio.new_event_loop()
        gate = {}

        async def handler(tool, params):
            gate["future"] = loop.create_future()
            return await gate["future"]

        io = ChatIO(state, lambda s: None, lambda: None, handler, loop)
        t = threading.Thread(target=loop.run_forever, daemon=True)
        t.start()
        try:
            answers = []
            worker = threading.Thread(target=lambda: answers.append(io.request_permission("execute_command", {})))
            worker.start()
            for _ in range(100):
                if "future" in gate:
                    break
                time.sleep(0.01)
            loop.call_soon_threadsafe(gate["future"].set_result, PERMISSION_YES)
            worker.join(2)
            assert answers == [PERMISSION_YES]

            gate.clear()
            worker = threading.Thread(target=lambda: answers.append(io.request_permission("execute_command", {})))
            worker.start()
            for _ in range(100):
                if "future" in gate:
                    break
                time.sleep(0.01)
            io.cancel_pending()
            worker.join(2)
            assert answers[-1] == PERMISSION_NO
        finally:
            loop.call_soon_threadsafe(loop.stop)
            t.join(2)
            loop.close()


# ---------------------------------------------------------------- app (headless)

class TestAgentChatAppHeadless:
    def _run(self, monkeypatch, responses, keys, initial=None):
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
        out = []

        async def scenario(chat, pipe):
            run = asyncio.ensure_future(chat.run_async(initial))
            for chunk in keys:
                await asyncio.sleep(0.15)
                # wait for the agent to go idle before the next input
                for _ in range(100):
                    if not chat.state.busy:
                        break
                    await asyncio.sleep(0.02)
                pipe.send_text(chunk)
            await asyncio.wait_for(run, timeout=5)

        with create_pipe_input() as pipe:
            with create_app_session(input=pipe, output=DummyOutput()):
                chat = app_mod.AgentChatApp(MagicMock(), history=InMemoryHistory())
                chat.write = out.append
                chat.io.write = out.append
                asyncio.run(scenario(chat, pipe))
        return chat, built, "\n".join(out)

    def test_ctrl_space_opens_completion_not_selection(self, monkeypatch):
        from prompt_toolkit.buffer import Buffer
        calls = []
        monkeypatch.setattr(Buffer, "start_selection", lambda self, *a, **k: calls.append("selection"))
        orig = Buffer.start_completion
        monkeypatch.setattr(Buffer, "start_completion", lambda self, *a, **k: (calls.append("completion"), orig(self, *a, **k)))
        chat, _, _ = self._run(monkeypatch, [], ["hello ", "\x00", "\x03"])
        assert "completion" in calls and "selection" not in calls

    def test_send_message_and_exit(self, monkeypatch):
        chat, built, output = self._run(
            monkeypatch,
            [{"response_to_user": "Hi there", "action": {"agent_target": "STOP"}}],
            ["hello agent\r", "\x04"],  # enter, then ctrl+d
        )
        assert "hello agent" in output
        assert "Hi there" in output
        assert "Done" in output
        assert inbox_messages(built["conn"].requests[0]) == ["hello agent"]

    def test_help_command(self, monkeypatch):
        _, built, output = self._run(monkeypatch, [], ["/help\r", "\x04"])
        assert "/resume" in output and "ctrl+j" in output
        assert built["conn"].requests == []

    def test_clear_starts_new_session(self, monkeypatch):
        captured = {}
        from ai.agents.chat_ui import app as app_mod
        original = app_mod.AgentChatApp.new_session

        def spy(self):
            captured["before"] = self.session_id
            original(self)
            captured["after"] = self.session_id

        monkeypatch.setattr(app_mod.AgentChatApp, "new_session", spy)
        _, _, output = self._run(monkeypatch, [], ["/clear\r", "\x04"])
        assert captured["before"] != captured["after"]
        assert "new session" in output

    def test_compact_reports_context_and_memory(self, monkeypatch):
        calls = []

        def fake_compact(self, session_id):
            calls.append(session_id)
            return {"session": True, "summarized": 2, "pruned": 5, "ltm": True, "insights": 3,
                    "reflection_error": None}

        monkeypatch.setattr(AgentOrchestrator, "compact_session", fake_compact)
        _, _, output = self._run(monkeypatch, [], ["/compact\r", "\x04"])
        assert len(calls) == 1
        assert "2 tool result(s) summarized" in output and "5 history entries dropped" in output
        assert "3 insight(s)" in output

    def test_compact_empty_session_without_ltm(self, monkeypatch):
        _, _, output = self._run(monkeypatch, [], ["/compact\r", "\x04"])
        assert "nothing saved" in output and "long-term memory is disabled" in output

    def test_thoughts_toggle(self, monkeypatch):
        config = ProgramConfig.get_current()
        before = bool(config.get(ProgramSetting.AGENT_THOUGHT, False))
        self._run(monkeypatch, [], ["/thoughts\r", "\x04"])
        assert bool(config.get(ProgramSetting.AGENT_THOUGHT, False)) is (not before)
        config.set(ProgramSetting.AGENT_THOUGHT, before)


def test_expand_mentions(tmp_path):
    from ai.agents.chat_ui.app import expand_mentions
    f = tmp_path / "notes.txt"
    f.write_text("hello file")
    text = f"look at @{f} please and @missing.txt"
    expanded = expand_mentions(text)
    assert "hello file" in expanded and "missing.txt" not in expanded.split("--- Attached Files ---")[1]
    assert expand_mentions("no mentions") == "no mentions"


class TestCtrlC:
    def _app(self, monkeypatch, responses):
        import ai.agents.agent as agent_mod
        from ai.agents.chat_ui import app as app_mod
        from prompt_toolkit.history import InMemoryHistory

        def fake_build(prog, pipeline, io=None, directory_manager=None):
            orch, conn, reg = make_orchestrator(responses, io=io)
            return orch

        monkeypatch.setattr(agent_mod, "build_orchestrator", fake_build)
        history = InMemoryHistory()
        chat = app_mod.AgentChatApp(MagicMock(), history=history)
        out = []
        chat.write = out.append
        chat.io.write = out.append
        return chat, history, out

    def _drive(self, chat, pipe, steps):
        async def scenario():
            run = asyncio.ensure_future(chat.run_async())
            for wait_for, keys in steps:
                for _ in range(200):
                    if wait_for(chat):
                        break
                    await asyncio.sleep(0.02)
                await asyncio.sleep(0.1)
                pipe.send_text(keys)
            await asyncio.wait_for(run, timeout=5)
        asyncio.run(scenario())

    def test_single_ctrl_c_exits_when_idle(self, monkeypatch):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat, _, _ = self._app(monkeypatch, [])
            self._drive(chat, pipe, [(lambda c: True, "\x03")])
        assert not chat.app.is_running

    def test_ctrl_c_with_draft_exits_and_keeps_draft(self, monkeypatch):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat, history, _ = self._app(monkeypatch, [])
            self._drive(chat, pipe, [(lambda c: True, "half typed idea"), (lambda c: True, "\x03")])
        assert "half typed idea" in list(history.load_history_strings())

    def test_ctrl_c_while_busy_interrupts_then_exits(self, monkeypatch):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput

        def slow(payload):
            # Block until the UI cancels the turn.
            for _ in range(300):
                if chat.orchestrator.cancel_event.is_set():
                    break
                time.sleep(0.01)
            return {"action": {"agent_target": "STOP"}}

        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat, _, out = self._app(monkeypatch, [slow])
            self._drive(chat, pipe, [
                (lambda c: True, "do something slow\r"),
                (lambda c: c.state.busy, "\x03"),          # interrupt
                (lambda c: not c.state.busy, "\x03"),      # now idle -> exit
            ])
        text = "\n".join(out)
        assert "Interrupted" in text
        assert not chat.app.is_running


class TestStuckModelCall:
    """A model call that ignores cancellation (e.g. remote API before its first token)."""

    def _setup(self, monkeypatch, responses):
        return TestCtrlC()._app(monkeypatch, responses)

    def test_interrupt_is_immediate_and_next_message_waits(self, monkeypatch):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput

        def stubborn(payload):
            time.sleep(1.0)  # does not look at the cancel flag
            return {"response_to_user": "LATE RESULT", "action": {"agent_target": "STOP"}}

        timings = {}
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat, _, out = self._setup(monkeypatch, [stubborn, {"response_to_user": "second answer", "action": {"agent_target": "STOP"}}])

            async def scenario():
                run = asyncio.ensure_future(chat.run_async())
                await asyncio.sleep(0.2)
                pipe.send_text("slow request\r")
                await asyncio.sleep(0.3)
                assert chat.state.busy
                t = time.monotonic()
                pipe.send_text("\x03")
                while chat.state.busy:
                    await asyncio.sleep(0.01)
                timings["idle_after"] = time.monotonic() - t
                pipe.send_text("next message\r")        # must wait for the stubborn call
                await asyncio.sleep(0.1)
                assert not chat.state.busy and chat._waiting_message == "next message"
                for _ in range(300):
                    if "second answer" in "\n".join(out):
                        break
                    await asyncio.sleep(0.01)
                for _ in range(300):
                    if not chat.state.busy:
                        break
                    await asyncio.sleep(0.01)
                pipe.send_text("\x03")
                await asyncio.wait_for(run, timeout=5)

            asyncio.run(scenario())

        text = "\n".join(out)
        assert timings["idle_after"] < 0.3
        assert "Interrupted" in text
        assert "LATE RESULT" not in text          # discarded
        assert "second answer" in text            # waiting message ran afterwards

    def test_ctrl_c_twice_exits_even_if_call_still_running(self, monkeypatch):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput

        def hang(payload):
            time.sleep(3)
            return {"action": {"agent_target": "STOP"}}

        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat, _, _ = self._setup(monkeypatch, [hang])

            async def scenario():
                run = asyncio.ensure_future(chat.run_async())
                await asyncio.sleep(0.2)
                pipe.send_text("hang\r")
                await asyncio.sleep(0.3)
                start = time.monotonic()
                pipe.send_text("\x03")
                await asyncio.sleep(0.1)
                pipe.send_text("\x03")
                await asyncio.wait_for(run, timeout=2)
                return time.monotonic() - start

            elapsed = asyncio.run(scenario())
        assert elapsed < 1.0


# ---------------------------------------------------------------- SELF target

SELF_PIPELINE = {
    "entry_point": "MASTER",
    "max_iterations": 10,
    "agents": {
        "MASTER": {"role": "management", "tools": [], "allowed_targets": ["ENGINEER", "STOP"], "prompt_file_path": "m.md"},
        "ENGINEER": {"role": "engineer", "tools": [], "allowed_targets": ["MASTER"], "prompt_file_path": "e.md"},
        "SECRETARY": {"role": "secretary", "tools": [], "allowed_targets": ["MASTER"], "prompt_file_path": "s.md"},
    },
}


class TestSelfTarget:
    def test_self_resolves_to_the_acting_agent(self):
        orch, conn, _ = make_orchestrator([
            {"action": {"agent_target": "ENGINEER", "message_to_target": "build it"}},  # MASTER
            {"action": {"agent_target": "SELF", "message_to_target": "note to self"}},  # ENGINEER
            {"action": {"agent_target": "MASTER"}},                                     # ENGINEER again
            {"action": {"agent_target": "STOP"}},                                       # MASTER
        ], pipeline=SELF_PIPELINE)
        orch.run_loop("go", "s-self")
        assert [r["config"]["role"] for r in conn.requests] == ["management", "engineer", "engineer", "management"]

    def test_self_is_valid_even_when_not_in_allowed_targets(self):
        orch, _, _ = make_orchestrator([], pipeline=SELF_PIPELINE)
        config = SELF_PIPELINE["agents"]["SECRETARY"]
        orch.memory = MagicMock()
        assert orch._process_agent_response({"action": {"agent_target": "self"}}, "SECRETARY", config) == "SECRETARY"
        # Not rejected as an invalid target; the only note is how to end a turn that called no tool.
        messages = [c.args[1]["message"] for c in orch.memory.add_message_to_agent.call_args_list]
        assert not any("Invalid transition target" in m for m in messages)
        assert len(messages) == 1 and "called no tool" in messages[0]

    def test_prompt_shows_self_instead_of_own_name(self):
        orch, conn, _ = make_orchestrator([
            {"action": {"agent_target": "ENGINEER"}},   # MASTER
            {"action": {"agent_target": "MASTER"}},     # ENGINEER
            {"action": {"agent_target": "STOP"}},       # MASTER
        ], pipeline={**SELF_PIPELINE, "agents": {
            **SELF_PIPELINE["agents"],
            "ENGINEER": {**SELF_PIPELINE["agents"]["ENGINEER"], "allowed_targets": ["ENGINEER", "MASTER", "USER"]},
        }})
        orch.run_loop("go", "s-self-prompt")
        targets = [r["config"]["allowed_targets"] for r in conn.requests]
        assert targets[0] == ["SELF", "ENGINEER", "STOP"]        # MASTER never sees MASTER
        assert targets[1] == ["SELF", "MASTER", "USER"]          # ENGINEER never sees ENGINEER


# ---------------------------------------------------------------- /model

class TestModelSwitch:
    class _Loop:
        def call_soon_threadsafe(self, fn, *args):
            fn(*args)

    def _chat(self, monkeypatch, built):
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        import ai.agents.agent as agent_mod
        from ai.agents.chat_ui import app as app_mod

        def fake_build(prog, pipeline, io=None, directory_manager=None):
            orch, _, _ = make_orchestrator([], io=io)
            built.append(orch)
            return orch

        monkeypatch.setattr(agent_mod, "build_orchestrator", fake_build)
        monkeypatch.setattr("ai.services.prompt_loader.PromptLoader.load_system_prompt",
                            staticmethod(lambda config, file: "sys"))
        out = []
        with create_pipe_input() as pipe:
            with create_app_session(input=pipe, output=DummyOutput()):
                prog = MagicMock()
                prog.models.active_model_name = "big.json"
                chat = app_mod.AgentChatApp(prog, history=InMemoryHistory())
        chat.write = out.append
        chat.loop = self._Loop()
        return chat, out

    def _found(self, monkeypatch, found=True):
        from ai.services.model_orchestrator import ModelOrchestrator
        monkeypatch.setattr(ModelOrchestrator, "find_config_file",
                            staticmethod(lambda name: f"/models/{name}" if found else None))

    def _run_sync(self, monkeypatch):
        from ai.agents.chat_ui import app as app_mod

        import threading as real_threading

        class SyncThread:
            def __init__(self, target, args=(), **kw):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args)

        # Only app.py's threads run inline (the module, not the real threading, is replaced).
        fake = MagicMock(wraps=real_threading)
        fake.Thread = SyncThread
        monkeypatch.setattr(app_mod, "threading", fake)

    def test_switch_uses_server_and_rebuilds_orchestrator(self, monkeypatch):
        from ai.services import local_server
        built = []
        chat, out = self._chat(monkeypatch, built)
        self._found(monkeypatch)
        self._run_sync(monkeypatch)
        monkeypatch.setattr(local_server, "server_mode", lambda config: local_server.AUTO)
        session, first = chat.session_id, chat.orchestrator

        chat.switch_model("small.json")

        args, kwargs = chat.prog.models.load.call_args
        assert args[0] == "small" and kwargs["use_server"] is True and kwargs["raise_errors"] is True
        assert chat.orchestrator is built[-1] and chat.orchestrator is not first
        assert chat.session_id == session
        assert chat._loading_model is None
        assert any("Model: small" in line for line in out)

    def test_failed_load_keeps_previous_model(self, monkeypatch):
        built = []
        chat, out = self._chat(monkeypatch, built)
        self._found(monkeypatch)
        self._run_sync(monkeypatch)
        models = chat.prog.models
        old_llm = models.llm
        first = chat.orchestrator
        models.load.side_effect = RuntimeError("boom")

        chat.switch_model("small")

        assert models.llm is old_llm and models.active_model_name == "big.json"
        assert chat.orchestrator is first
        assert any("Could not load small: boom" in line for line in out)

    def test_unknown_config_is_not_loaded(self, monkeypatch):
        chat, out = self._chat(monkeypatch, [])
        self._found(monkeypatch, found=False)
        chat.switch_model("nope")
        chat.prog.models.load.assert_not_called()
        assert any("No model config 'nope'" in line for line in out)

    def test_input_held_while_loading(self, monkeypatch):
        chat, _ = self._chat(monkeypatch, [])
        chat._loading_model = "small"
        started = []
        monkeypatch.setattr(chat, "_start_turn", started.append)
        chat.submit("hello")
        assert started == []


class TestCompactSession:
    class FakeLTM:
        def __init__(self):
            self.added, self.reflections = [], 0

        def add_memory(self, content, source=None, memory_type=None, **kw):
            self.added.append((content, memory_type))

        def trigger_reflection(self):
            self.reflections += 1
            return 2

    def _orchestrator(self, monkeypatch, ltm):
        orch, conn, _ = make_orchestrator([])
        conn.send_raw_request = lambda prompt, system_prompt=None: "distilled facts"
        monkeypatch.setattr(orch, "_initialize_modules", lambda: setattr(orch, "vector_memory", ltm))
        return orch

    def test_compresses_saved_session_and_reflects(self, monkeypatch):
        orch, _, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        orch.run_loop("first", "s-compact")
        state = orch.session_manager.get_session()
        mem = state["memory"]["agents"]["MASTER"]
        mem["history"] = [{"from": "USER", "message": f"m{i}"} for i in range(8)]
        mem["messages_received"] = [{"from": "SYSTEM", "tool": "read_file", "result": {"status": "SUCCESS", "content": "x" * 10000}}]
        orch.session_manager.commit(state)

        ltm = self.FakeLTM()
        orch2 = self._orchestrator(monkeypatch, ltm)
        report = orch2.compact_session("s-compact")

        # m0 (the original request) survives with the last 3: 4 of 8 pruned
        assert report["session"] and report["summarized"] == 1 and report["pruned"] == 4
        assert report["insights"] == 2 and ltm.reflections == 1
        assert ltm.added == [("distilled facts", "distilled_observation")]
        saved = AgentSessionManager("s-compact").get_session()["memory"]["agents"]["MASTER"]
        assert [m["message"] for m in saved["history"]] == ["m0", "m5", "m6", "m7"]
        assert saved["messages_received"][0]["result"]["summary"] == "distilled facts"

    def test_no_session_still_reflects(self, monkeypatch):
        ltm = self.FakeLTM()
        report = self._orchestrator(monkeypatch, ltm).compact_session("s-none")
        assert report["session"] is False and report["insights"] == 2

    def test_lean_session_is_not_committed_again(self, monkeypatch):
        orch, _, _ = make_orchestrator([{"action": {"agent_target": "STOP"}}])
        orch.run_loop("hi", "s-lean")
        before = len(AgentSessionManager._read_lines(orch.session_manager.session_path))
        orch2 = self._orchestrator(monkeypatch, None)
        report = orch2.compact_session("s-lean")
        assert report["session"] and not report["summarized"] and not report["pruned"] and not report["ltm"]
        assert len(AgentSessionManager._read_lines(orch2.session_manager.session_path)) == before


# ---------------------------------------------------------------- web UI (server link)

class FakeLink:
    endpoint = "http://127.0.0.1:9999"

    def __init__(self):
        self.events, self.updates = [], []

    def emit(self, event):
        self.events.append(event)

    def update(self, **changes):
        self.updates.append(changes)

    def close(self):
        pass


class TestSharedWithTheWeb:
    """The chat mirrors its turns to the server link and runs what the web sends."""

    def _run(self, monkeypatch, responses, steps):
        import ai.agents.agent as agent_mod
        from ai.agents.chat_ui import app as app_mod
        from prompt_toolkit.application import create_app_session
        from prompt_toolkit.history import InMemoryHistory
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput

        built = {}

        def fake_build(prog, pipeline, io=None, directory_manager=None):
            orch, conn, reg = make_orchestrator(responses, io=io)
            built.update(orch=orch, conn=conn)
            return orch

        monkeypatch.setattr(agent_mod, "build_orchestrator", fake_build)
        out = []

        async def scenario(chat):
            run = asyncio.ensure_future(chat.run_async())
            await asyncio.sleep(0.1)
            for step in steps:
                await step(chat)
            await asyncio.sleep(0.05)
            chat.exit()
            await asyncio.wait_for(run, timeout=5)

        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            chat = app_mod.AgentChatApp(MagicMock(), history=InMemoryHistory())
            chat.write = out.append
            chat.io.write = out.append
            chat.link = FakeLink()
            asyncio.run(scenario(chat))
        return chat, built, "\n".join(out)

    @staticmethod
    async def idle(chat):
        for _ in range(250):
            if not chat.state.busy and chat.worker is None:
                return
            await asyncio.sleep(0.02)

    def test_web_message_runs_as_a_turn_and_is_mirrored(self, monkeypatch):
        async def send(chat):
            chat._on_remote_command({"type": "message", "text": "from the browser"})
            await asyncio.sleep(0.05)
            await self.idle(chat)

        chat, built, output = self._run(
            monkeypatch, [{"response_to_user": "Hello web", "action": {"agent_target": "STOP"}}], [send])
        assert inbox_messages(built["conn"].requests[0]) == ["from the browser"]
        assert "from the web UI" in output
        kinds = [e["type"] for e in chat.link.events]
        assert kinds[0] == "user" and kinds[-1] == "done"
        assert chat.link.events[0]["data"] == {"origin": "web"}
        assert any(e["type"] == "message" and "Hello web" in (e.get("text") or "") for e in chat.link.events)

    def test_web_message_is_never_a_command(self, monkeypatch):
        async def send(chat):
            chat._on_remote_command({"type": "message", "text": "/exit"})
            await asyncio.sleep(0.05)
            await self.idle(chat)
            assert chat.app.is_running

        chat, built, _ = self._run(
            monkeypatch, [{"response_to_user": "ok", "action": {"agent_target": "STOP"}}], [send])
        assert inbox_messages(built["conn"].requests[0]) == ["/exit"]

    def test_web_answers_the_permission(self, monkeypatch):
        async def send(chat):
            chat._on_remote_command({"type": "message", "text": "run it"})
            for _ in range(250):
                if chat._permission_request:
                    break
                await asyncio.sleep(0.02)
            ask = next(e for e in chat.link.events if e["type"] == "permission")
            assert ask["tool"] == "execute_command" and ask["request_id"] == chat._permission_request
            chat._on_remote_command({"type": "permission", "request_id": "wrong", "decision": "yes"})
            await asyncio.sleep(0.05)
            assert chat._permission_request == ask["request_id"]  # still open
            chat._on_remote_command({"type": "permission", "request_id": ask["request_id"], "decision": "yes"})
            await asyncio.sleep(0.05)
            await self.idle(chat)

        chat, built, _ = self._run(monkeypatch, [
            {"action": {"tool_name": "execute_command", "tool_parameters": {"command": "echo hi"}}},
            {"response_to_user": "ran", "action": {"agent_target": "STOP"}}], [send])
        answered = [e for e in chat.link.events if e["type"] == "permission_answered"]
        assert answered and answered[0]["data"] == {"decision": "yes"}

    def test_web_cancel_interrupts(self, monkeypatch):
        gate = threading.Event()

        async def send(chat):
            chat._on_remote_command({"type": "message", "text": "slow one"})
            await asyncio.sleep(0.1)
            assert chat.state.busy
            chat._on_remote_command({"type": "cancel"})
            await asyncio.sleep(0.05)
            assert not chat.state.busy
            gate.set()

        def slow(payload):
            gate.wait(3)
            return {"response_to_user": "late", "action": {"agent_target": "STOP"}}

        chat, _, _ = self._run(monkeypatch, [slow], [send])
        assert {"type": "done", "reason": "cancelled"} in chat.link.events

    def test_session_switch_updates_the_link(self, monkeypatch):
        async def switch(chat):
            chat.new_session()

        chat, _, _ = self._run(monkeypatch, [], [switch])
        assert chat.link.updates[-1]["session_id"] == chat.session_id


class FakeControl:
    endpoint = "http://127.0.0.1:9999"

    def __init__(self, inbox=None):
        self.calls, self.inbox, self.forget = [], list(inbox or []), False
        self.ids = iter(["a1", "a2", "a3"])

    def _call(self, method, path, body=None, timeout=None, protected=False):
        self.calls.append((method, path, body))
        if method == "POST" and path.endswith("/attached"):
            return {"attach_id": next(self.ids)}
        if self.forget and "/a1" in path:
            raise RuntimeError("http://127.0.0.1:9999: Attached session 'a1' not found.")
        if path.endswith("/events") or method in ("PATCH", "DELETE"):
            return {"last_seq": 1}
        if "/inbox" in path:
            time.sleep(0.05)
            out, self.inbox = self.inbox, []
            return out
        raise AssertionError(path)


class TestServerLink:
    def _link(self, control, commands):
        from ai.agents.chat_ui.server_link import ServerLink
        link = ServerLink(control, {"session_id": "s", "cwd": "/w", "pipeline": "default", "model": "m"},
                          commands.append)
        assert link._register()
        return link

    def test_registers_pushes_merged_tokens_and_detaches(self):
        control = FakeControl()
        link = self._link(control, [])
        assert control.calls[0] == ("POST", "/api/v1/agent/attached",
                                    {"session_id": "s", "cwd": "/w", "pipeline": "default", "model": "m",
                                     "pid": link.info["pid"]})
        for event in ({"type": "user", "text": "hi"}, {"type": "token", "text": "a"},
                      {"type": "token", "text": "b"}, {"type": "done", "reason": "done", "data": {"x": object()}}):
            link.emit(event)
        assert link._flush()
        method, path, body = control.calls[-1]
        assert path == "/api/v1/agent/attached/a1/events"
        assert [e["type"] for e in body["events"]] == ["user", "token", "done"]
        assert body["events"][1]["text"] == "ab" and isinstance(body["events"][2]["data"]["x"], str)
        link.close()
        assert control.calls[-1][:2] == ("DELETE", "/api/v1/agent/attached/a1")

    def test_inbox_commands_reach_the_chat(self):
        commands = []
        link = self._link(FakeControl(inbox=[{"type": "message", "text": "go"}]), commands)
        link.start()
        for _ in range(100):
            if commands:
                break
            time.sleep(0.02)
        link.close()
        assert commands == [{"type": "message", "text": "go"}]

    def test_registers_again_when_the_server_forgot_it(self):
        control = FakeControl()
        link = self._link(control, [])
        control.forget = True
        link.emit({"type": "user", "text": "x"})
        assert not link._flush()
        assert link.attach_id is None
        assert link._register() and link.attach_id == "a2"


def test_modules_without_get_instance_are_skipped():
    """The voice module (TTS) is in the registry but isn't a BaseModule: the agent must still start."""
    import copy

    class VoiceLike:  # like VibeVoiceModule: no get_instance, no tools
        pass

    modules = MagicMock()
    modules.items.return_value = [("voice", VoiceLike())]
    orchestrator = AgentOrchestrator(
        llm_connector=FakeConnector([]),
        tool_registry=FakeRegistry(),
        pipeline_config=copy.deepcopy(PIPELINE),
        module_registry=modules,
        io=RecordingIO(),
    )
    orchestrator._initialize_modules()
