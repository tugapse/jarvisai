# ToolCategory (`src/ai/tools/category.py`)

This file defines the `ToolCategory` abstract base class, which serves as the required contract for grouping and validating agent tools before they are presented to the agent.

## Look here to
- How to validate a custom class against the `ToolCategory` contract.
- What constraints apply to the `name` and `description` attributes of a tool category.
- Where to find the list of tools associated with a category via `get_category_tools`.
- How to check if a function adheres to the required documentation standards for agent consumption.

## Not here
- The specific implementation details of built-in tool modules (e.g., knowledge, memory).
- The registration process where categories are validated against the `ToolRegistry`.
- The definition of the `@tool` decorator itself.

## How it works
### Validating a Category
1. An instance of a class inheriting from `ToolCategory` is passed to `validate_category`.
2. `validate_category` checks if the instance is a `ToolCategory`.
3. It validates `category.name` against `CATEGORY_NAME_RE` and checks for non-empty string type.
4. It validates `category.description` for being non-empty, single-line, and under `MAX_DESCRIPTION_CHARS`.
5. It calls `category.get_category_tools()` to retrieve all candidate functions.
6. For each function, it verifies it is callable, has a name, is marked with `_is_tool`, and has a non-empty docstring.
7. It checks if functions with named parameters include an "Args:" section in their docstring.
8. It validates `category.hil_tools` against the names of the tools returned by `get_category_tools()`.
9. If all checks pass, it returns a dictionary mapping tool names to the callable functions.

## Changing it
### Modifying Category Name Validation
1. Update the `CATEGORY_NAME_RE` regex if the allowed format for `name` needs to change.
2. Adjust the error message in `validate_category` if the validation logic needs refinement.

### Changing Description Limits
1. Modify the `MAX_DESCRIPTION_CHARS` constant to change the length limit for `description`.
2. Update the corresponding error message within `validate_category`.

## Contracts & pitfalls
- `name` must match `CATEGORY_NAME_RE` (lowercase letters, digits, '_', starting with a letter).
- `description` must be a single line and not exceed `MAX_DESCRIPTION_CHARS`.
- Tools must be explicitly marked with `_is_tool = True` (implied by the check `not getattr(fn, "_is_tool", False)`).
- Functions with named parameters must contain an "Args:" section in their docstring.
- `hil_tools` must only contain names of tools actually present in the category.

## Configuration
No configuration.
