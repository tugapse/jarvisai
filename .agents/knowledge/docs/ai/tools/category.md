# ToolCategory (`src/ai/tools/category.py`)

This file defines the contract (`ToolCategory`) that groups of agent tools must implement, controlling how tools are exposed to the agent system.

## Look here to
- How to validate a custom group of tools against the `ToolCategory` contract.
- What properties (`name`, `description`, `hil`) must a custom tool category implement.
- Where to find the required structure for a tool category's implementation (`get_category_tools`).
- How to check if a function signature meets the documentation requirements for agent consumption.

## Not here
- The actual implementation of specific tools (e.g., `git_status` example).
- The registry that collects and uses these categories (ToolRegistry, mentioned in docstring).
- The mechanism for unlocking categories (the `open_tools` call).

## How it works
### Validating a Category
1. Call `validate_category(category)` with an instance of a class inheriting from `ToolCategory`.
2. The function checks if the instance is a `ToolCategory`.
3. It validates `category.name` against `CATEGORY_NAME_RE` and ensures `category.description` is non-empty and under `MAX_DESCRIPTION_CHARS`.
4. It calls `category.get_category_tools()` to retrieve all associated functions.
5. For each function, it verifies it is callable, has a name, is marked with `_is_tool`, has a docstring, and that if it has named parameters, the docstring contains "Args:".
6. It verifies that `category.hil_tools` (if present) only contains names of tools actually returned by `get_category_tools()`.
7. Returns a dictionary mapping tool names to the callable functions.

## Changing it
### Modifying Category Name Validation
1. Update the regular expression `CATEGORY_NAME_RE` if naming conventions need to change.
2. Update the error message within `validate_category` to reflect the new rules.

### Changing Description Length Limit
1. Modify the constant `MAX_DESCRIPTION_CHARS`.
2. Update the corresponding error message within `validate_category`.

## Contracts & pitfalls
- `name` must match `CATEGORY_NAME_RE` (lowercase letters, digits, '_', starting with a letter).
- `description` must be non-empty and contain no newlines, limited to `MAX_DESCRIPTION_CHARS`.
- All functions returned by `get_category_tools()` must be marked with `_is_tool=True` and possess a docstring.
- If a tool has named parameters, its docstring *must* contain "Args:".
- `hil_tools` must only contain names of tools present in the category.

## Configuration
No configuration.
