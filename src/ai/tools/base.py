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
    """
    Retrieves the current project root directory.

    This checks the thread-specific run root first, falling back to the globally
    defined PROJECT_ROOT if no specific run context is set.

    Returns:
        str: The absolute path to the project root.
    """
    return _RUN_ROOT.get() or PROJECT_ROOT


def run_root() -> Optional[str]:
    """
    Returns the folder of the agent run on this thread, or None if not running
    within a specific agent execution context.

    Returns:
        Optional[str]: The thread-specific run root path, or None.
    """
    return _RUN_ROOT.get()


def working_directory() -> str:
    """
    Determines the current working directory for the agent's context.

    This prioritizes the thread-specific run root; otherwise, it returns the
    process's current working directory.

    Returns:
        str: The effective working directory.
    """
    return _RUN_ROOT.get() or os.getcwd()


@contextmanager
def project_root(path: str):
    """
    Context manager that temporarily sets the project root and working directory
    for the current thread.

    This ensures that any path resolution or tool execution within the 'with' block
    uses the specified 'path' as the effective project root.

    Args:
        path: The path to be used as the project root for the duration of the context.

    Yields:
        None
    """
    token = _RUN_ROOT.set(os.path.realpath(path))
    try:
        yield
    finally:
        _RUN_ROOT.reset(token)


def tool(func: Optional[Callable] = None, *, hil: bool = False):
    """
    Decorator to mark a function as an agent tool, enabling system discovery and registration.

    If ``hil`` is True, the tool is marked as requiring human intervention (Human In The Loop).

    Args:
        func: The callable function to be decorated. If None, the decorator acts as a marker factory.
        hil: If True, the tool always requires user approval before execution.

    Returns:
        Callable: The decorated function or the marker function.
    """
    def mark(fn: Callable) -> Callable:
        fn._is_tool = True
        fn._hil = bool(hil) or bool(getattr(fn, "_hil", False))
        return fn

    return mark(func) if func is not None else mark


def tool_requires_approval(fn: Callable, category=None) -> bool:
    """
    Checks if a tool requires explicit user approval before execution.

    Approval is required if the tool itself is marked as HIL, or if its associated
    category mandates approval (either globally or by listing specific tools).

    Args:
        fn: The tool function to check.
        category: An optional object representing the tool's category metadata.

    Returns:
        bool: True if the tool requires user approval, False otherwise.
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
    Discovers and aggregates all functions decorated with ``@tool`` from specified sources.

    It iterates through modules, callables, or iterables provided, collecting any
    function marked as a tool.

    Args:
        *sources: A variable list of sources, which can be ModuleType, callable, or iterable.

    Returns:
        Dict[str, Callable]: A dictionary mapping the tool's name (string) to the function object.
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
    Resolves a path provided by an LLM into an absolute, normalized path strictly
    contained within the project boundaries.

    This function enforces security by ensuring the resolved path does not escape
    the project root, even when dealing with symbolic links.

    Args:
        params: A dictionary expected to contain path keys ('path', 'filepath', or 'location').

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
    Converts an absolute system path obtained from the filesystem back into the
    project-relative '@ROOT' format suitable for LLM consumption.

    If the path is outside the project, it is marked as "EXTERNAL_PATH".

    Args:
        full_path: The absolute path obtained from the filesystem.

    Returns:
        str: The path represented in the @ROOT format (e.g., "@ROOT/file.txt"),
             or "EXTERNAL_PATH" if outside the project.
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
    Calculates the path relative to the project root, formatted for LLM consumption.

    The result uses '/' as a separator, and '.' represents the root directory itself.
    Returns None if the path is determined to be outside the project boundaries.

    Args:
        path: The absolute path to make relative.
        root: An optional absolute path to use as the reference root. If None,
              it defaults to the current project root.

    Returns:
        Optional[str]: The relative path string, or None if outside the root.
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
    """
    Internal helper to determine if 'path' is inside 'folder' and return the relative path.

    Handles case-insensitivity for Windows compatibility.

    Args:
        path: The path being checked.
        folder: The reference folder.

    Returns:
        Optional[str]: The relative path string using '/', or None if outside.
    """
    if os.path.normcase(path) == os.path.normcase(folder):
        return "."
    prefix = folder.rstrip(os.sep) + os.sep  # 'C:\\' and '/' already end with one
    if os.path.normcase(path).startswith(os.path.normcase(prefix)):
        return path[len(prefix):].replace(os.sep, "/")
    return None

def ensure_list(input_val: Any) -> List[str]:
    """
    Ensures that the input value is returned as a list of strings.

    It intelligently handles various input types:
    - If it's already a list, it is returned as is.
    - If it's a string, it attempts to parse it as a JSON list if it looks like one;
      otherwise, it treats the string as a single element.
    - If it's any other type, it returns an empty list.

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