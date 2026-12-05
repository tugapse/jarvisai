# ai/cli/tools.py (`ai/cli/tools.py`)

This file provides the command-line interface for managing user-defined agent tools, specifically allowing users to generate skeleton files for new tools.

## Look here to
- How do I generate a new tool skeleton file using the CLI?
- Where is the logic for sanitizing a tool name into a valid file/function name?
- What are the rules for the structure of a generated user tool file?
- How can I see the command structure for `ai tools`?

## Not here
- The actual loading mechanism for user tools is handled elsewhere (see `ai/tools/__init__.py`).
- The definition of `ToolCategory` is in `ai/tools/category.py`.
- The base CLI command definitions are in `ai/cli/base.py`.

## How it works
### Creating a tool skeleton
1. The entry point is triggered via the `ai tools create NAME` command, which calls `create_tool`.
2. `create_tool` validates the input `args.create_tool` and calls `tool_base_name` to sanitize the name.
3. If the base name is valid, it determines the target file path within the user tools directory using `directory_manager.get_user_tools_directory()`.
4. It checks if the file already exists; if so, it exits with an error.
5. `build_tool_skeleton` generates the full Python source code string, which includes boilerplate for `ToolCategory` and the `@tool` function.
6. The content is written to the file path, and success/failure messages are outputted using `ai.color.Color`.

## Changing it
### Modifying tool name sanitization
1. Adjust the regular expression or logic within `tool_base_name` to change how raw input strings are converted to valid Python identifiers.
2. Ensure any changes to `tool_base_name` are tested against the CLI execution path in `create_tool`.

### Altering the generated tool skeleton structure
1. Modify the f-string template inside `build_tool_skeleton` to change the boilerplate code, imports, or structure of the generated `.py` file.
2. Note that changes here affect the expected structure read by the tool loader (which relies on `ai.tools.category` and `ai.tools.base`).

## Contracts & pitfalls
- Tool names provided to `create_tool` must be convertible to a valid identifier by `tool_base_name` (alphanumeric, underscores, no leading digits/underscores unless prefixed).
- The generated skeleton relies on the existence and structure of `ai.tools.category` and `ai.tools.base` for correct loading.
- The tool loader expects the category name derived from the function name to adhere to specific length and character constraints (2-40 lowercase letters, digits, or '_').
- The `create_tool` function relies on `directory_manager` to correctly locate the user tools directory.

## Configuration
No configuration.
