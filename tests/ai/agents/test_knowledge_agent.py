"""The knowledge agent pipeline (ai knowledge query): no MCP, knowledge and memory of every project."""

import sys
import uuid
from unittest.mock import MagicMock

import pytest

import ai.functions as ai_functions

sys.modules.setdefault("ai.core.terminal_ui", MagicMock())
sys.modules.setdefault("ai.program", MagicMock())

from ai.agents import agent_orchestrator as orch_mod
from ai.agents.agent_orchestrator import AgentOrchestrator
from tests.ai.agents.test_knowledge_auto_update import Connector, QuietIO, Registry

TOOLS = ["list_projects", "search_knowledge", "get_component", "knowledge_neighbors", "find_symbol",
         "read_doc", "query_memory", "remember"]
PIPELINE = {"entry_point": "LIBRARIAN", "max_iterations": 5, "scope": "all", "mcp": False,
            "agents": {"LIBRARIAN": {"role": "management", "prompt_file_path": "k.md",
                                     "allowed_targets": ["LIBRARIAN", "USER"], "tools": TOOLS}}}


class KnowledgeModule:
    db_path = None
    use_vectors = False
    registry = None

    def ensure_project(self, root):  # pragma: no cover - must not be used in this mode
        raise AssertionError("all-projects mode must not load only this folder")


class MemoryModule:
    db_path = "/tmp/unused"
    kwargs = {}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_functions, "get_root_directory", MagicMock(return_value=str(tmp_path)))
    loads = []
    monkeypatch.setattr(orch_mod.MCPBridge, "load_from_configs", lambda self, paths: loads.append(paths))

    def _make(pipeline=PIPELINE):
        modules = MagicMock()
        modules.items.return_value = []
        orch = AgentOrchestrator(Connector([]), Registry(), pipeline, modules, io=QuietIO())
        return orch, loads

    return _make


def test_no_mcp_servers_or_admin_tools(make):
    orch, loads = make()
    assert loads == [] and not hasattr(orch, "mcp_bridge")
    assert orch._allowed_tools("LIBRARIAN") == TOOLS


def test_normal_pipelines_still_get_mcp(make):
    pipeline = {**PIPELINE, "mcp": True}
    orch, loads = make(pipeline)
    assert loads and "list_mcp_servers" in orch._allowed_tools("LIBRARIAN")


def test_all_projects_knowledge_and_memory_open_once(make, monkeypatch):
    import ai.modules.knowledge.multi as multi
    import ai.modules.vector_memory.multi_scope as multi_scope
    from ai.modules.knowledge.multi import MultiProjectKnowledge

    kb_calls, ltm_calls = [], []

    def from_registry(**kw):
        kb_calls.append(kw)
        return MultiProjectKnowledge({})

    class FakeLTM:
        def __init__(self, **kw):
            ltm_calls.append(kw)
            self.tools = None

    monkeypatch.setattr(multi.MultiProjectKnowledge, "from_registry", staticmethod(from_registry))
    monkeypatch.setattr(multi_scope, "MultiScopeMemory", FakeLTM)
    orch, _ = make()
    orch.module_registry.items.return_value = [("vector_memory", MemoryModule()), ("knowledge", KnowledgeModule())]
    orch.run_loop("hello", session_id=f"s-{uuid.uuid4().hex}")
    orch.run_loop("again", session_id=f"s-{uuid.uuid4().hex}")
    assert len(kb_calls) == 1 and len(ltm_calls) == 1
    assert isinstance(orch.knowledge, MultiProjectKnowledge)
    assert isinstance(orch.vector_memory, FakeLTM)
