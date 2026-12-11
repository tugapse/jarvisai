# ai/cli/tools.py (`ai/cli/tools.py`)

This file manages the command-line interface for creating new, user-defined agent tools and defines the structure for those tools.

## Look here to
- How do I create a new tool skeleton file using the CLI?
- Where is the logic for sanitizing a tool name into a valid file/function name?
- What is the required structure for a new user tool file?
- How can I modify the default skeleton content generated for a tool?

## Not here
- The actual loading mechanism for user tools is handled elsewhere (see `ai/tools/__init__.md`).
- The definition of `ToolCategory` is in `ai/tools/category.md`.
- The base CLI command structure is defined in `ai/cli/base.md`.

## How it works
### Creating a tool skeleton via CLI
1. The `register` function sets up the `tools` command structure using `add_command` and `add_actions` from `ai/cli/base.py`.
2. The `create` subcommand is registered, accepting a `create_tool` argument (the desired tool name).
3. When `create_tool` is called, it first validates the input using `tool_base_name` to ensure it meets naming conventions.
4. It determines the target file path within the user tools directory using `directory_manager.get_user_tools_directory()`.
5. It generates the boilerplate code using `build_tool_skeleton(function_name)`.
6. The skeleton content is written to the file path, and success/failure messages are outputted using `ai/color.py`.

### Tool Skeleton Generation Flow
1. `build_tool_skeleton` takes a function name and derives a `category` name by sanitizing the input.
2. It constructs a `class_name` based on the derived category.
3. It returns a multi-line string containing the full Python source code template, including imports from `ai/tools` and `ai/tools.base`.

## Changing it
### Adding a new CLI action to `ai tools`
1. Modify the `register` function to add a new subcommand to the `tools_command` parser.
2. Define a new handler function that accepts `prog`, `args`, and `directory_manager`.
3. Register the new handler function within the `MAINTENANCE` tuple if it should run before model loading.

### Altering tool naming conventions
1. Modify the `tool_base_name` function to change the regex or prefixing logic applied to the raw input string.
2. Ensure that any downstream logic relying on the output of `tool_base_name` (like `create_tool`) is updated if the naming rules change.

## Contracts & pitfalls
- The tool name provided to `create_tool` must be convertible to a valid base name by `tool_base_name` or the process will exit with an error.
- The generated skeleton relies on the existence and structure of `ai.tools.category` and `ai.tools.base`.
- The tool skeleton assumes the tool function accepts one string argument (`argument: str`) and returns a dictionary.
- The `create_tool` function relies on `directory_manager` to correctly locate the user tools directory.

## Configuration
No configuration.
