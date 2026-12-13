"""
The built-in tool categories: every package of ``ai/tools/`` that declares ``TOOLS``.

A category package (``ai/tools/<category>/``) holds its tools in ``tools.py`` and declares, in
its ``__init__.py``::

    from ai.tools.web.tools import web_search, web_read

    CATEGORY = "web"                                  # the name agents pass to open_tools
    DESCRIPTION = "Search the web and read pages."   # one line, at most 120 characters
    ORDER = 40                                        # place in the category list (optional)
    TOOLS = [web_search, web_read]

It is found here and loaded as the module ``tools_<category>`` by the ModuleRegistry: on by
default, off with ``"TOOLS_<CATEGORY>_ENABLED": false`` in config.json. Packages without
``TOOLS`` (knowledge, memory, mcp) hold categories that need a store or a bridge; their
modules register them.
"""

import importlib
import pkgutil
from functools import lru_cache
from typing import List, Tuple

MODULE_PREFIX = "tools_"


def module_name(category: str) -> str:
    """
    Constructs the full module name used for loading tools from a given category.

    Args:
        category: The category name (e.g., 'web').

    Returns:
        The fully qualified module name (e.g., 'tools_web').
    """
    return f"{MODULE_PREFIX}{category}"


@lru_cache(maxsize=1)
def categories() -> Tuple[str, ...]:
    """
    Discovers and returns a tuple of all built-in tool category names.

    Categories are sorted first by their defined ORDER, and then alphabetically by name.

    Returns:
        A tuple containing the names of the discovered tool categories.
    """
    import ai.tools as package
    found = []
    for info in pkgutil.iter_modules(package.__path__):
        if not info.ispkg:
            continue
        module = importlib.import_module(f"ai.tools.{info.name}")
        if getattr(module, "TOOLS", None) is None:
            continue
        found.append((getattr(module, "ORDER", 1000), getattr(module, "CATEGORY", info.name), info.name))
    return tuple(package_name for _, _, package_name in sorted(found))


def module_names() -> List[str]:
    """
    Generates a list of module names corresponding to all available built-in tool categories.

    Returns:
        A list of strings, where each string is the module name (e.g., 'tools_web').
    """
    return [module_name(c) for c in categories()]


def create_module(category: str):
    """
    Creates a ToolModule instance for a specified built-in tool category.

    This function dynamically loads the category package, extracts its tools,
    and initializes the ToolModule wrapper.

    Args:
        category: The name of the category (e.g., 'web').

    Returns:
        A ToolModule instance representing the category's tools.
    """
    from ai.modules.base_module import ToolModule
    category = category.removeprefix(MODULE_PREFIX)
    package = importlib.import_module(f"ai.tools.{category}")
    return ToolModule(module_name(category), package.TOOLS, category=getattr(package, "CATEGORY", category),
                      description=getattr(package, "DESCRIPTION", ""))