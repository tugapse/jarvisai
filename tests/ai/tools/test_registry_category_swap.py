"""The knowledge agent's all-projects categories replace the per-project ones in the shared registry, and back."""

from unittest.mock import MagicMock

from ai.modules.vector_memory.memory_tools import MemoryTools
from ai.modules.vector_memory.multi_scope import MultiMemoryTools
from ai.tools.tool_registry import ToolRegistry


def test_memory_categories_swap_both_ways():
    registry = ToolRegistry()
    saved = (dict(registry._tools), dict(registry._categories), dict(registry._tool_category))
    try:
        registry.register_category(MemoryTools(MagicMock()))
        registry.register_category(MultiMemoryTools(MagicMock()))
        assert type(registry._categories["memory"]) is MultiMemoryTools
        assert "trigger_reflection" not in registry.get_all_tools()
        registry.register_category(MemoryTools(MagicMock()))
        assert type(registry._categories["memory"]) is MemoryTools
    finally:
        registry._tools, registry._categories, registry._tool_category = saved
