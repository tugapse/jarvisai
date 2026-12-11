# Tool Loader (`src/ai/tools/tool_loader.py`)

This file is responsible for dynamically discovering, importing, and registering user-defined tools and tool categories located within a specified directory.

## Look here to
- How do I load tools from a custom directory path?
- Where is the logic to scan a directory for Python tool modules?
- How are tools that are decorated with `@tool` but not placed in a `ToolCategory` registered or flagged?
- What happens if an imported tool module fails to load or violates the `ToolCategory` contract?

## Not here
- The definition of what constitutes a tool or a category: see [ai/tools/category.md](/ai/tools/category.md).
- The central registry where tools are stored: this file interacts with the `ToolRegistry` object passed in.
- The logging mechanism used for reporting loading status: see [ai/functions.md](/ai/functions.md).

## How it works
### Loading and Registering User Tools
1. Check if `user_tools_dir` exists; if not, log a WARNING and exit.
2. Insert `user_tools_dir` into `sys.path` to allow relative imports within the user tools.
3. Iterate over sorted files in `user_tools_dir`, skipping non-`.py` or `_` prefixed files.
4. For each file, use `importlib.util.spec_from_file_location` and `importlib.util.module_from_spec` to dynamically load the module.
5. Execute the module (`spec.loader.exec_module(module)`).
6. Scan the loaded module using `_categories_in` to find subclasses of `ToolCategory` defined within that module.
7. For each found class, instantiate it and register its tools with the provided `registry` via `registry.register_category(cls())`, updating a `categorized` set.
8. Scan the module using `_loose_tools` to find functions marked with `_is_tool` that were not categorized.
9. If `_loose_tools` returns items, raise a `ToolCategoryError` detailing the uncategorized functions.
10. In the `finally` block, remove `user_tools_dir` from `sys.path`.

## Changing it
### Adding a new tool directory path
1. Modify the calling code to pass the desired path string to `load_and_register_user_tools`.
2. Ensure the path provided is a valid directory structure containing tool modules.

### Modifying tool loading behavior
1. Change the filtering logic in `load_and_register_user_tools` to include or exclude specific file patterns.
2. Adjust the logic in `_categories_in` if the definition of a local `ToolCategory` subclass needs to change (e.g., allowing imported subclasses).

## Contracts & pitfalls
- The `ToolRegistry` object passed to `load_and_register_user_tools` must support `register_category`.
- User tool modules must adhere to the `ToolCategory` contract defined in [ai/tools/category.md](/ai/tools/category.md).
- If a tool function is decorated with `@tool` but does not belong to any `ToolCategory` subclass in the module, it will cause an `ImportError` via `ToolCategoryError`.
- The function relies on manipulating `sys.path`; ensure cleanup in the `finally` block is robust.

## Configuration
No configuration.
