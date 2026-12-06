"""The tool list the pipeline editor offers: tool modules plus knowledge and long-term memory."""

from ai.modules.server.services import pipelines


class _Modules:
    """A module registry with only knowledge and/or memory active."""

    def __init__(self, knowledge=False, memory=False):
        self._active = {"knowledge": object() if knowledge else None, "vector_memory": object() if memory else None}

    def __getitem__(self, key):
        return self._active.get(key)

    def tool_categories(self):
        return []


def _by_name(tools):
    return {t["name"]: t for t in tools}


def test_knowledge_and_memory_tools_are_listed_with_their_category():
    tools = _by_name(pipelines.list_tools(_Modules(knowledge=True, memory=True), [], set()))
    for name in ("search_knowledge", "get_component", "knowledge_neighbors", "find_symbol", "read_doc",
                 "knowledge_status", "update_knowledge", "ingest_knowledge", "list_projects"):
        assert tools[name]["category"] == "knowledge", name
    for name in ("query_memory", "remember", "trigger_reflection"):
        assert tools[name]["category"] == "memory", name
    assert tools["search_knowledge"]["description"]


def test_inactive_modules_add_no_tools():
    tools = _by_name(pipelines.list_tools(_Modules(), [], set()))
    assert "search_knowledge" not in tools
    assert "query_memory" not in tools
