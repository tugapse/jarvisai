# Base Tooling Utilities (`src/ai/tools/base.py`)

This file provides core infrastructure for defining, discovering, and safely manipulating file paths for agent tools within the project structure.

## Look here to
- How do I mark a function as an agent tool, and should it require human approval?
- Where is the logic to safely resolve a path provided by an LLM, ensuring it stays within the project boundaries?
- How can I collect all functions decorated with `@tool` from multiple source modules?
- What is the mechanism for converting an absolute filesystem path back into the `@ROOT` format for LLM consumption?

## Not here
- The specific implementation details of individual tools are located in modules like `ai.modules.tools_*`.
- The global project root definition is read from `os.getcwd()` at runtime, but tests can override it by setting `ai.tools.base.PROJECT_ROOT`.

## How it works
### Tool Registration Flow
1. A function is decorated with `@tool` or `@tool(hil=True)` to mark it as discoverable.
2. `collect_tools` iterates over provided sources (modules, callables, or iterables).
3. For each candidate, it checks if `getattr(candidate, "_is_tool", False)` is true.
4. If true, the function and its name are added to the `found` dictionary, keyed by function name.

### Path Resolution Flow (`resolve_path`)
1. `resolve_path` extracts a raw path from `params` using fallbacks (`path`, `filepath`, `location`, or `"."`).
2. It handles potential LLM errors by checking if `raw_path` is a list or dict, extracting the first string value if necessary.
3. It enforces string type safety on `raw_path`.
4. The path is normalized by removing `@ROOT/` or `@ROOT`.
5. The absolute target path is constructed using `os.path.join(root, normalized)`.
6. A security check compares the common path of the project root and the resolved path; if they do not match, a `PermissionError` is raised.
7. The absolute target path is returned.

### Path Sanitization Flow (`sanitize_output_path`)
1. `sanitize_output_path` takes an absolute `full_path`.
2. It checks if `full_path` starts with the project root obtained via `get_project_root()`.
3. If it starts with the root, it calculates the relative path.
4. If the relative path is `.` (the root itself), it returns `@ROOT`; otherwise, it returns the path prefixed with `@ROOT/` with OS separators replaced by `/`.
5. If the path is outside the root, it returns `"EXTERNAL_PATH"`.

## Changing it
### Modifying Tool Approval Logic
1. Change the logic inside `tool_requires_approval` to alter when `hil` is checked against the category object.
2. If modifying the category check, ensure the category object structure is respected, as it is read by `tool_requires_approval`.

### Changing Path Resolution Security Boundaries
1. Modify the `os.path.commonpath` check within `resolve_path` to change the definition of what constitutes "inside" the project.
2. Ensure that the `root` variable used in the security check correctly reflects the intended project boundary.

## Contracts & pitfalls
- `PROJECT_ROOT` is initialized to `os.getcwd()` and can be modified directly to override the root for testing purposes.
- `resolve_path` strictly enforces that the resolved path must share the same common path prefix as the project root, otherwise it raises `PermissionError`.
- `sanitize_output_path` relies on `get_project_root()` returning a consistent, absolute path for accurate boundary checking.
- `ensure_list` handles JSON strings within input values; if JSON parsing fails, it defaults to treating the entire string as a single list element.

## Configuration
No configuration.
