"""
Shared building blocks for agent tools.

Tool implementations live in ``ai.tools.<category>`` packages; this module
holds what they share: the ``@tool`` marker, the project root that ``@ROOT``
refers to, and path helpers that keep tools inside the project.
"""

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from types import ModuleType
from typing import Any, Callable, Dict, Iterable, List, Optional

# Directory that '@ROOT' refers to. Read through get_project_root() at call time so
# tests (and embedders) can repoint it by assigning ai.tools.base.PROJECT_ROOT.
PROJECT_ROOT = os.getcwd()

# The folder of the agent run on this thread (server runs, several at a time). It wins over
# PROJECT_ROOT, so concurrent runs never see each other's folder; unset elsewhere (the CLI).
_RUN_ROOT: ContextVar[Optional[str]] = ContextVar("ai_run_root", default=None)


def get_project_root() -> str:
    return _RUN_ROOT.get() or PROJECT_ROOT


def run_root() -> Optional[str]:
    """The folder of the agent run on this thread, or None outside a server run."""
    return _RUN_ROOT.get()


def working_directory() -> str:
    """Where relative paths and per-folder state belong: the run's folder, else the process cwd."""
    return _RUN_ROOT.get() or os.getcwd()


@contextmanager
def project_root(path: str):
    """Runs the block with ``path`` as @ROOT and working directory, for this thread only."""
    token = _RUN_ROOT.set(os.path.realpath(path))
    try:
        yield
    finally:
        _RUN_ROOT.reset(token)


def tool(func: Optional[Callable] = None, *, hil: bool = False):
    """
    Decorator to mark a function as an agent tool, so the system discovers and registers it.

    ``@tool`` or ``@tool(hil=True)``: with ``hil`` the tool always asks the user before it runs
    (human in the loop), as if it were in HIL_TOOLS. Use it for tools that delete or change data.
    """
    def mark(fn: Callable) -> Callable:
        fn._is_tool = True
        fn._hil = bool(hil) or bool(getattr(fn, "_hil", False))
        return fn

    return mark(func) if func is not None else mark


def tool_requires_approval(fn: Callable, category=None) -> bool:
    """
    True when a tool declares in code that it needs the user's approval: ``@tool(hil=True)``,
    or its category sets ``hil = True`` (every tool) or lists it in ``hil_tools``.
    """
    if getattr(fn, "_hil", False):
        return True
    if category is None:
        return False
    if getattr(category, "hil", False) is True:
        return True
    return getattr(fn, "__name__", None) in set(getattr(category, "hil_tools", ()) or ())


def collect_tools(*sources: Any) -> Dict[str, Callable]:
    """
    Collects @tool functions from modules, iterables of functions, or functions.

    Returns:
        {tool_name: function}, in discovery order.
    """
    found: Dict[str, Callable] = {}
    for source in sources:
        if isinstance(source, ModuleType):
            candidates: Iterable[Any] = (getattr(source, name) for name in dir(source))
        elif callable(source):
            candidates = [source]
        else:
            candidates = source
        for candidate in candidates:
            if callable(candidate) and getattr(candidate, "_is_tool", False):
                found[candidate.__name__] = candidate
    return found


# --- PATH HELPERS ---
def resolve_path(params: Dict[str, Any]) -> str:
    """
    Resolves a path with strict type-safety to prevent 'normalize' crashes.

    Args:
        params: A dictionary containing path keys ('path', 'filepath', or 'location').

    Returns:
        str: The absolute, normalized path within the project root.

    Raises:
        PermissionError: If the resolved path attempts to access outside the project boundaries.
    """
    # 1. Extraction with fallback
    raw_path = params.get("path") or params.get("filepath") or params.get("location") or "."

    # 2. Resilience: If the LLM sent a list or a nested dictionary by mistake
    if isinstance(raw_path, list) and len(raw_path) > 0:
        raw_path = raw_path[0]
    elif isinstance(raw_path, dict):
        # Extract the first string value found in the dict, or default to root
        raw_path = next((v for v in raw_path.values() if isinstance(v, str)), ".")

    # 3. Type Enforcement: Ensure we have a string before calling .replace() or os.path
    if not isinstance(raw_path, str):
        raw_path = str(raw_path) if raw_path is not None else "."

    # 4. Normalization
    normalized = raw_path.replace("@ROOT/", "").replace("@ROOT", ".")
    root = os.path.realpath(get_project_root())
    absolute_target = os.path.abspath(os.path.join(root, normalized))

    # 5. Security Check: compare whole path components after resolving symlinks, so neither
    # a sibling folder sharing the prefix (/ws2 vs /ws) nor a link pointing outside gets through.
    resolved = os.path.realpath(absolute_target)
    if os.path.commonpath([root, resolved]) != root:
        raise PermissionError(f"Access denied: {raw_path} is outside project boundaries.")

    return absolute_target

def sanitize_output_path(full_path: str) -> str:
    """
    Converts absolute system paths back into the @ROOT format for LLM consumption.

    Args:
        full_path: The absolute path obtained from the filesystem.

    Returns:
        str: The path represented in the @ROOT format, or "EXTERNAL_PATH" if outside the project.
    """
    try:
        relative = project_relative(full_path)
        if relative is None:
            return "EXTERNAL_PATH"
        return "@ROOT" if relative == "." else f"@ROOT/{relative}"
    except Exception:
        return "@ROOT/unknown"


def project_relative(path: str, root: Optional[str] = None) -> Optional[str]:
    """
    ``path`` relative to the project root, with '/' ('.' for the root itself), or None when it is
    outside. Tools work under the root's real path (resolve_path), so the root counts as given and
    as its real path: a link, or a Windows short name like FABIOA~1. Whole folder names are
    compared (/ws2 is not inside /ws), without case on Windows.
    """
    path = os.path.normpath(os.path.abspath(path))
    given = os.path.normpath(os.path.abspath(root or get_project_root()))
    relative = _relative_inside(path, given)
    if relative is None:
        real = os.path.realpath(given)
        if real != given:
            relative = _relative_inside(path, real)
    return relative


def _relative_inside(path: str, folder: str) -> Optional[str]:
    """``path`` relative to ``folder`` with '/' ('.' for the folder), or None outside it (both normalized)."""
    if os.path.normcase(path) == os.path.normcase(folder):
        return "."
    prefix = folder.rstrip(os.sep) + os.sep  # 'C:\\' and '/' already end with one
    if os.path.normcase(path).startswith(os.path.normcase(prefix)):
        return path[len(prefix):].replace(os.sep, "/")
    return None

def ensure_list(input_val: Any) -> List[str]:
    """
    Helper to ensure input is a list of strings, handling various input formats (str, list, JSON string).

    Args:
        input_val: The value to check and convert.

    Returns:
        List[str]: A list containing the string representations of the input.
    """
    if isinstance(input_val, list):
        return input_val
    if isinstance(input_val, str):
        cleaned = input_val.strip()
        if cleaned.startswith("'") and cleaned.endswith("'"):
            cleaned = cleaned[1:-1]
        if cleaned.startswith("[") and cleaned.endswith("]"):
            try:
                return json.loads(cleaned)
            except:
                return [cleaned]
        return [cleaned]
    return []


# Backwards-compatible private names
_resolve_path = resolve_path
_sanitize_output_path = sanitize_output_path
