# Base Tooling Utilities (`src/ai/tools/base.py`)

This file provides shared infrastructure for defining, discovering, and safely interacting with agent tools, including path resolution relative to the project root.

## Look here to
- How do I mark a function as an agent tool, especially one that requires human approval?
- Where is the logic to safely resolve a path provided by an LLM against the project boundaries?
- How can I collect all registered tools from multiple source modules?
- What is the mechanism for temporarily changing the project root for a specific thread execution?

## Not here
- The specific implementation details of individual tool logic (these are in `ai.tools.<category>`).
- The definition of the project root itself (it is initialized via `os.getcwd()` and can be overridden via `ai.tools.base.PROJECT_ROOT`).
- The overall agent execution flow (this file only provides the building blocks).

## How it works
### Tool Discovery Flow
1. `collect_tools` iterates over provided `sources` (modules, callables, or iterables).
2. For each `source`, it extracts candidates (functions/methods).
3. It checks if a candidate has the `_is_tool` attribute set to `True`.
4. If it is a tool, it is added to the `found` dictionary using its `__name__` as the key.

### Path Resolution Flow (`resolve_path`)
1. `resolve_path` extracts a raw path from `params` using keys: "path", "filepath", or "location", defaulting to ".".
2. It handles resilience by checking if `raw_path` is a list or dictionary, extracting the first string value if necessary.
3. It enforces type safety, ensuring `raw_path` is a string, defaulting to "." if not.
4. It normalizes the path by removing "@ROOT/" or "@ROOT" markers.
5. It calculates the `absolute_target` by joining the project root (`get_project_root()`) and the normalized path.
6. It performs a security check: it resolves both the project root and the target path to their real paths and verifies that the common path is exactly the project root.
7. If the security check passes, it returns the `absolute_target`. Otherwise, it raises `PermissionError`.

### Path Sanitization Flow (`sanitize_output_path`)
1. `sanitize_output_path` takes an absolute `full_path`.
2. It checks if `full_path` starts with the current project root (`get_project_root()`).
3. If it is within the root, it calculates the relative path.
4. It returns the path formatted as "@ROOT" or "@ROOT/relative/path", or "EXTERNAL_PATH" if outside the project.

### Thread Context Flow (`project_root` contextmanager)
1. The `project_root(path)` context manager captures the current thread's `_RUN_ROOT` value using `_RUN_ROOT.set(os.path.realpath(path))`.
2. The code block inside the `try` yields execution using the new root.
3. In the `finally` block, `_RUN_ROOT.reset(token)` restores the original thread context.

## Changing it
### Modifying Tool Approval Logic
1. If you need to change how `tool_requires_approval` determines necessity, modify the logic within `tool_requires_approval`.
2. If you want to change the default behavior for tools, adjust the `hil` default in the `@tool` decorator definition.

### Altering Path Security Boundaries
1. To change the security check logic in `resolve_path`, modify the comparison in step 5 of `resolve_path`.
2. If you need to change the default path used when no path is provided, modify the fallback in step 1 of `resolve_path`.

## Contracts & pitfalls
- `get_project_root()` prioritizes the thread-local `_RUN_ROOT` over the global `PROJECT_ROOT`.
- `resolve_path` strictly enforces that resolved paths must reside within the project boundaries defined by `get_project_root()`, otherwise `PermissionError` is raised.
- `project_root` modifies thread-local state (`_RUN_ROOT`); ensure cleanup via `finally` block is always executed.
- `sanitize_output_path` relies on `get_project_root()` being accurate for correct relative path generation.

## Configuration
No configuration.
