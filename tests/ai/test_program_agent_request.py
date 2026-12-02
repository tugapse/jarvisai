"""/agent in the plain chat: runs with build_orchestrator and always gives the prompt back."""
import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def program_module(monkeypatch):
    """The real ai.program (some agent tests replace it in sys.modules with a MagicMock)."""
    current = sys.modules.get("ai.program")
    if current is None or isinstance(current, MagicMock):
        monkeypatch.delitem(sys.modules, "ai.program", raising=False)
        current = importlib.import_module("ai.program")
    return current


def _program(module):
    prog = module.Program.__new__(module.Program)  # no model, no modules: only what the handler uses
    prog.agent = None
    prog.chat = MagicMock()
    return prog


def test_agent_request_runs_and_releases_the_prompt(program_module):
    prog = _program(program_module)
    orchestrator = MagicMock()
    with patch.object(program_module, "build_orchestrator", return_value=orchestrator) as build:
        prog._handle_agent_run_requested("list the TODOs")
    build.assert_called_once_with(prog)
    orchestrator.run_loop.assert_called_once()
    assert orchestrator.run_loop.call_args[0][0] == "list the TODOs"
    prog.chat.terminate_command.assert_called_once()


def test_agent_request_releases_the_prompt_on_failure(program_module):
    prog = _program(program_module)
    with patch.object(program_module, "build_orchestrator", side_effect=ValueError("no LLM")):
        prog._handle_agent_run_requested("x")
    prog.chat.terminate_command.assert_called_once()


def test_chat_tool_declared_hil_asks_before_running(program_module, monkeypatch):
    from types import SimpleNamespace
    prog = _program(program_module)
    monkeypatch.setattr(program_module.Program, "_ensure_llm_loaded", lambda self: None)
    prog.models = SimpleNamespace(llm=SimpleNamespace(HIL_TOOLS=[]))
    prog.tool_registry = MagicMock()
    prog.tool_registry.requires_approval = lambda name: name == "delete_task"
    asked = []
    prog._request_human_permission = lambda name, args: asked.append(name) or False
    prog._record_interaction = lambda *a: None

    prog._process_tool_call({"name": "delete_task", "args": {"task_id": 1}})
    prog._process_tool_call({"name": "get_project", "args": {}})

    assert asked == ["delete_task"]
    assert [c.args[0] for c in prog.tool_registry.execute_tool.call_args_list] == ["get_project"]
