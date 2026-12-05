# Tool Loader (`ai/tools/tool_loader.py`)

This file is responsible for dynamically discovering, importing, and registering custom tools defined in Python files within a specified user tools directory into the `ToolRegistry`.

## Look here to
- How do I load tools from a custom directory path?
- Where is the logic to find classes that inherit from `ToolCategory` within a loaded module?
- How are functions decorated with `@tool` that don't belong to a category handled?
- What happens if a user tool file fails to import or violates the `ToolCategory` contract?

## Not here
- The definition of what constitutes a valid tool or category: see [ai/tools/category.md](/ai/tools/category.md).
- The structure and methods of the `ToolRegistry` itself: see the type hint for `ToolRegistry` in the file.
- Logging implementation details: handled by `ai.functions.py` ([ai/functions.md](/ai/functions.md)).

## How it works
### Loading User Tools
1. Checks if `user_tools_dir` exists; if not, logs a warning and exits.
2. Inserts `user_tools_dir` into `sys.path` to allow relative imports between user tools.
3. Iterates over sorted files in `user_tools_dir`, skipping non-`.py` or `_` prefixed files.
4. For each file, it uses `importlib.util.spec_from_file_location` and `spec.loader.exec_module` to dynamically load the module.
5. It calls `_categories_in(module)` to find all non-abstract `ToolCategory` subclasses defined in the module.
6. For each found class, it instantiates it and calls `registry.register_category(cls())`, updating the `categorized` set.
7. It calls `_loose_tools(module, categorized)` to find functions marked with `_is_tool` that were not categorized.
8. If `loose` tools exist, it raises a `ToolCategoryError`, requiring them to be moved into a category.
9. The `finally` block ensures `user_tools_dir` is removed from `sys.path`.

## Changing it
### Adding a new directory for user tools
1. Modify the calling code to pass the desired path to `load_and_register_user_tools`.
2. Ensure the directory exists, or the function will log a warning and skip loading.
3. If the directory needs to be searched recursively, modify the `os.listdir` loop to use `os.walk`.
4. Update any tests to reflect the new directory structure.

### Changing the import mechanism
1. Modify the logic within the `try...except` block to use a different import mechanism (e.g., `importlib.import_module` if the path is already in `sys.path`).
2. Ensure the `sys.path` manipulation (`sys.path.insert(0, ...)` and `sys.path.remove(...)`) is correctly balanced for the new mechanism.

## Contracts & pitfalls
- User tool files must adhere to the `ToolCategory` contract defined in [ai/tools/category.md](/ai/tools/category.md) or define functions marked with `_is_tool` that are explicitly categorized.
- If a tool function is defined but not categorized, `ToolCategoryError` will be raised.
- The function relies on `sys.path` manipulation; ensure cleanup in the `finally` block is robust.
- The function assumes that classes inheriting from `ToolCategory` are defined directly within the module being loaded (`obj.__module__ == module.__name__`).

## Configuration
No configuration.
