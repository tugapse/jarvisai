"""``ai voice`` → agent: the chat UI's renderer, no typed replies, the answer spoken."""
import importlib
import io
import sys
import types
from unittest.mock import MagicMock

import pytest

from ai.agents.chat_ui.oneshot import VoiceAgentIO


@pytest.fixture
def program_mod(monkeypatch):
    """The real ai.program (some agent tests replace it in sys.modules with a MagicMock)."""
    current = sys.modules.get("ai.program")
    if current is None or isinstance(current, MagicMock):
        monkeypatch.delitem(sys.modules, "ai.program", raising=False)
        current = importlib.import_module("ai.program")
    return current


def test_voice_agent_io_never_waits_for_typed_replies():
    vio = VoiceAgentIO(out=io.StringIO(), read=lambda prompt: (_ for _ in ()).throw(AssertionError("read")),
                       interactive=True)
    assert vio.blocking_user_input is False
    assert vio.request_user_input("MASTER", "qual ficheiro?") == ""
    assert vio.can_ask_permission is True  # tool permissions are still asked on the keyboard


class FakeOrchestrator:
    def __init__(self, reasons):
        self.reasons, self.runs, self.closed = list(reasons), [], False
        self.llm_connector = types.SimpleNamespace(on_token=None)

    def run_loop(self, prompt, session_id):
        self.runs.append((prompt, session_id))
        reason = self.reasons.pop(0)
        return types.SimpleNamespace(reason=reason, message=f"answer to {prompt}")

    def close(self):
        self.closed = True


def make_program(monkeypatch, program_mod, reasons):
    built = []

    def build(prog, io=None, **kwargs):
        assert isinstance(io, VoiceAgentIO)
        built.append(FakeOrchestrator(reasons))
        return built[-1]

    monkeypatch.setattr(program_mod, "build_orchestrator", build)
    prog = program_mod.Program.__new__(program_mod.Program)  # no config/LLM: only what run_agent_turn needs
    prog.agent = None
    spoken = []
    prog.speak = spoken.append
    return prog, built, spoken


def test_run_agent_turn_speaks_and_keeps_the_session_for_a_reply(monkeypatch, program_mod):
    prog, built, spoken = make_program(monkeypatch, program_mod, ["awaiting_user", "done", "done"])
    assert prog.run_agent_turn("cria um ficheiro") == "awaiting_user"
    assert prog.run_agent_turn("notas.txt", resume=True) == "done"
    assert prog.run_agent_turn("outra coisa") == "done"
    assert len(built) == 1  # one orchestrator for the whole voice session
    (_, s1), (_, s2), (_, s3) = built[0].runs
    assert s1 == s2 != s3
    assert spoken == ["answer to cria um ficheiro", "answer to notas.txt", "answer to outra coisa"]
    assert built[0].llm_connector.on_token is not None


def test_run_agent_turn_reports_errors(monkeypatch, program_mod):
    prog, built, spoken = make_program(monkeypatch, program_mod, [])
    errors = []
    monkeypatch.setattr(program_mod.func, "error", errors.append)
    assert prog.run_agent_turn("x") == "error"  # run_loop raised (no reasons left)
    assert errors and spoken == []
