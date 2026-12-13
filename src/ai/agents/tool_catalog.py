"""What an agent sees of its tools: categories until it opens them.

The prompt lists each category an agent may use (name + one-line description). The agent calls
``open_tools`` to unlock one or more categories; from its next step on, those categories' full
tool descriptions are in its prompt and it calls the tools by name. Tools registered outside any
category are always shown in full. Calling a tool of a closed category still works (the pipeline
allow-list is the permission gate): it simply opens that category.
"""

from typing import Any, Dict, Iterable, List, Optional, Tuple

OPEN_TOOLS = "open_tools"

OPEN_TOOLS_DOC = """- open_tools:
  Unlocks one or more tool categories. From your next step, their tools are listed in full under
  OPEN TOOLS and you call them by name. Open every category you expect to need in one call.

  Args:
      category (string): A category name from TOOL CATEGORIES. Repeat the tag to open several:
          <category>filesystem</category><category>knowledge</category>"""


def requested_categories(params: Dict[str, Any]) -> List[str]:
    """
    Extracts and normalizes category names from the parameters dictionary passed to open_tools.

    It checks for 'category', 'categories', or 'name' keys, handles various input types
    (single value, list, comma-separated string), and returns a unique, lowercase list of names.

    Args:
        params: A dictionary containing the parameters passed to the tool call.

    Returns:
        A list of unique, lowercase category names requested.
    """
    raw = None
    for key in ("category", "categories", "name"):
        if params.get(key):
            raw = params[key]
            break
    values = raw if isinstance(raw, (list, tuple)) else [raw]
    names: List[str] = []
    for value in values:
        for part in str(value or "").replace(";", ",").split(","):
            name = part.strip().strip("'\"").lower()
            if name and name not in names:
                names.append(name)
    return names


class ToolCatalog:
    """
    Groups an agent's allowed tools by category and renders the AVAILABLE TOOLS block.

    This class manages the presentation logic for tools, distinguishing between
    tools in closed categories, tools in open categories, and tools outside any category.
    """

    def __init__(self, registry: Any):
        """
        Initializes the ToolCatalog with a tool registry.

        Args:
            registry: An object providing access to tool metadata (e.g., get_tool_info, get_category).
        """
        self.registry = registry

    def _category_of(self, tool_name: str) -> Optional[str]:
        """
        Determines the category a specific tool belongs to using the registry.

        Args:
            tool_name: The name of the tool to check.

        Returns:
            The category name as a string, or None if the tool is not categorized.
        """
        lookup = getattr(self.registry, "category_of", None)
        return lookup(tool_name) if callable(lookup) else None

    def group(self, tool_names: Iterable[str]) -> Tuple[Dict[str, List[str]], List[str]]:
        """
        Separates a list of tool names into categorized groups and loose tools.

        Args:
            tool_names: An iterable of tool names to classify.

        Returns:
            A tuple containing:
            1. A dictionary mapping category names to lists of tool names within that category.
            2. A list of tool names that do not belong to any defined category.
        """
        categories: Dict[str, List[str]] = {}
        loose: List[str] = []
        for name in tool_names:
            category = self._category_of(name)
            if category:
                categories.setdefault(category, []).append(name)
            else:
                loose.append(name)
        return categories, loose

    def category_for(self, tool_name: str) -> Optional[str]:
        """
        Retrieves the category name associated with a given tool name.

        Args:
            tool_name: The name of the tool.

        Returns:
            The category name, or None if the tool is uncategorized.
        """
        return self._category_of(tool_name)

    def _info(self, name: str) -> str:
        """
        Retrieves the detailed information string for a specific tool from the registry.

        Args:
            name: The name of the tool.

        Returns:
            The formatted information string for the tool.
        """
        return self.registry.get_tool_info(name)

    def describe(self, tool_names: Iterable[str], open_categories: Iterable[str]) -> str:
        """
        Generates the complete string representation of available tools for the agent.

        This output distinguishes between closed categories (listed briefly), open categories (listed in full),
        and tools outside any category (listed in full).

        Args:
            tool_names: An iterable of all known tool names.
            open_categories: An iterable of category names that the agent has explicitly unlocked.

        Returns:
            A single string containing the formatted "AVAILABLE TOOLS" block.
        """
        categories, loose = self.group(tool_names)
        opened = [c for c in open_categories if c in categories]
        closed = [c for c in categories if c not in opened]
        if not categories:
            return "\n".join(self._info(name) for name in loose)

        lines: List[str] = []
        if closed:
            lines.append("TOOL CATEGORIES (closed: open them with open_tools to see and use their tools):")
            for name in closed:
                category = self.registry.get_category(name)
                lines.append(f"- {name}: {getattr(category, 'description', '') or ''}".rstrip())
        else:
            lines.append("TOOL CATEGORIES: all open.")

        lines.append("\nOPEN TOOLS:" if opened or loose else "\nOPEN TOOLS: none yet.")
        lines.append(OPEN_TOOLS_DOC)
        lines.extend(self._info(name) for name in loose)
        for name in opened:
            lines.append(f"# category: {name}")
            lines.extend(self._info(tool) for tool in categories[name])
            category = self.registry.get_category(name)
            extra = category.describe_open() if category is not None else None
            if extra:
                lines.append("  " + str(extra).replace("\n", "\n  "))
        return "\n".join(lines)

    def open(self, params: Dict[str, Any], tool_names: Iterable[str], open_categories: List[str]) -> Dict[str, Any]:
        """
        Processes a request to open tool categories via the open_tools mechanism.

        This method updates the provided `open_categories` list in place with newly unlocked categories.

        Args:
            params: The parameters dictionary from the tool call (e.g., containing 'category').
            tool_names: An iterable of all known tool names, used to determine available categories.
            open_categories: A list of currently open categories; this list is modified by the function.

        Returns:
            A dictionary summarizing the outcome of the operation (SUCCESS/FAILED, opened categories, etc.).
        """
        categories, _ = self.group(tool_names)
        requested = requested_categories(params)
        if not requested:
            return {"status": "FAILED", "error": "Parameter 'category' is required.",
                    "categories": list(categories)}

        opened, already, unknown = [], [], []
        for name in requested:
            if name not in categories:
                unknown.append(name)
            elif name in open_categories:
                already.append(name)
            else:
                open_categories.append(name)
                opened.append(name)

        result: Dict[str, Any] = {"status": "SUCCESS" if opened or already else "FAILED"}
        if opened:
            result["opened"] = {name: categories[name] for name in opened}
            result["note"] = "Their full descriptions are now under OPEN TOOLS. Call them by name in your next step."
        if already:
            result["already_open"] = already
        if unknown:
            result["unknown"] = unknown
            result["available_categories"] = list(categories)
            if not (opened or already):
                result["error"] = f"No such category: {', '.join(unknown)}."
        return result