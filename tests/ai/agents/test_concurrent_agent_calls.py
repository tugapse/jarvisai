"""Two agent runs on one model: per-thread run folders and model calls that never interleave."""

import os
import threading
import time
from types import SimpleNamespace

from ai.agents.llm_connector import LLMConnector, llm_call_lock
from ai.tools import base


def test_run_root_is_per_thread_and_restored(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    seen = {}
    ready = threading.Barrier(2)

    def work(name, folder):
        with base.project_root(str(folder)):
            ready.wait(2)  # both inside their block at the same time
            seen[name] = (base.get_project_root(), base.working_directory(),
                          base.resolve_path({"path": "@ROOT/x.txt"}))

    threads = [threading.Thread(target=work, args=("a", a)), threading.Thread(target=work, args=("b", b))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert seen["a"] == (os.path.realpath(a), os.path.realpath(a), os.path.join(os.path.realpath(a), "x.txt"))
    assert seen["b"][0] == os.path.realpath(b)
    assert base.run_root() is None and base.get_project_root() == base.PROJECT_ROOT


def test_session_and_memory_folders_follow_the_run_root(tmp_path):
    from ai.agents.session_manager import _working_directory
    from ai.modules.vector_memory.vector_memory import resolve_ltm_scope
    with base.project_root(str(tmp_path)):
        assert _working_directory() == os.path.realpath(tmp_path)
        assert resolve_ltm_scope("project", "s", None) == f"project:{os.path.realpath(tmp_path)}"


def _connector(llm, log, name, delay=0.05):
    connector = LLMConnector(llm)

    def generate(messages):
        log.append(("start", name, llm.system_prompt))
        time.sleep(delay)
        log.append(("end", name, llm.system_prompt))
        return name

    connector._generate = generate
    return connector


def test_calls_on_one_model_take_turns_with_their_own_system_prompt():
    llm = SimpleNamespace(system_prompt="")
    log = []
    a, b = _connector(llm, log, "A"), _connector(llm, log, "B")
    threads = [threading.Thread(target=c._execute_llm_call, args=([{"role": "system", "content": f"prompt {n}"},
                                                                    {"role": "user", "content": "x"}],))
               for c, n in ((a, "A"), (b, "B"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert [e[0] for e in log] == ["start", "end", "start", "end"]  # never interleaved
    for kind, name, prompt in log:
        assert prompt == f"prompt {name}"  # each generation saw its own prompt from start to end


def test_stop_generation_only_while_this_connector_generates():
    llm = SimpleNamespace(system_prompt="", stop_generation_event=threading.Event())
    idle = LLMConnector(llm)
    idle.stop_generation()
    assert not llm.stop_generation_event.is_set()  # another run's generation must go on

    running = LLMConnector(llm)
    started = threading.Event()

    def generate(messages):
        started.set()
        llm.stop_generation_event.wait(2)
        return ""

    running._generate = generate
    t = threading.Thread(target=running._execute_llm_call, args=([{"role": "user", "content": "x"}],))
    t.start()
    started.wait(2)
    idle.stop_generation()
    assert not llm.stop_generation_event.is_set()
    running.stop_generation()
    t.join(2)
    assert llm.stop_generation_event.is_set() and not t.is_alive()


def test_a_cancelled_call_waiting_for_the_model_returns_at_once():
    llm = SimpleNamespace(system_prompt="")
    connector = LLMConnector(llm)
    connector.cancel_event = threading.Event()
    called = []
    connector._generate = lambda messages: called.append(1) or "answer"
    with llm_call_lock(llm):  # another run holds the model...
        connector.cancel_event.set()  # ...and this run is cancelled meanwhile
    assert connector._execute_llm_call([{"role": "user", "content": "x"}]) == ""
    assert called == []


def test_orchestrator_cancel_uses_the_connector_stop(monkeypatch):
    from ai.agents.agent_orchestrator import AgentOrchestrator
    orch = AgentOrchestrator.__new__(AgentOrchestrator)
    orch.cancel_event = threading.Event()
    stops = []
    orch.llm_connector = SimpleNamespace(stop_generation=lambda: stops.append(1),
                                         llm=SimpleNamespace(stop_generation_event=threading.Event()))
    orch.cancel()
    assert orch.cancel_event.is_set() and stops == [1]
    assert not orch.llm_connector.llm.stop_generation_event.is_set()


def test_isolated_registries_never_share_tools():
    from ai.tools.tool_registry import ToolRegistry
    a, b = ToolRegistry.isolated(), ToolRegistry.isolated()
    a.register_tool("remember", lambda **k: "a")
    b.register_tool("remember", lambda **k: "b")
    assert a is not b and a is not ToolRegistry() and b is not ToolRegistry()
    assert a._tools["remember"]() == "a" and b._tools["remember"]() == "b"
    assert ToolRegistry() is ToolRegistry()  # the CLI keeps its singleton
