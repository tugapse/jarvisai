## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| tools | /cli/tools.py |

This component provides the command-line interface (CLI) functionality for managing custom agent tools. Its primary responsibility is to allow users to define, generate skeletons for, and register their own Python tools that can be utilized by the AI agent pipeline. It handles the parsing of CLI arguments related to tool creation and the generation of boilerplate code.

Architecturally, this module acts as a CLI controller for the tool management subsystem. It interfaces with the core application via functions like `add_command` and `add_actions` from [ai.cli.base](/ai/cli/base.md), and it relies on services like `directory_manager` to correctly place generated files within the user-specific tool directory, which is essential for the tool loader to discover them.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the 'tools' command group with the main command parser, setting up subcommands like 'create'. |
| `add_legacy` | Function | Adds a legacy command-line argument (`--create-tool`) to a parser instance. |
| `tool_base_name` | Function | Sanitizes a raw string input into a valid, filesystem-safe base name suitable for Python files and functions. |
| `build_tool_skeleton` | Function | Generates the complete Python source code string for a new user tool, including necessary imports and class definitions. |
| `create_tool` | Function | The main handler function that orchestrates the creation of a new tool skeleton file based on CLI input. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `create_tool` function first validates the input name using `tool_base_name`. It then determines the target file path within the user tools directory, ensuring the directory exists. If the file does not exist, it calls `build_tool_skeleton` to generate the content, which includes defining a decorated `@tool` function and a `ToolCategory` class. Finally, it writes this content to the specified file path.
- **Side Effects:** The code explicitly reads and writes to the filesystem (`open(file_path, "w", ...)`). It also calls functions from `ai.functions` which likely manage output streams and error reporting.
- **Error Handling:** It handles cases where the tool name is invalid (via `tool_base_name` checks), where the target file already exists, and general I/O exceptions during file writing, exiting gracefully upon failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `os`, `sys`
- **Internal:** [ai.cli.base](/ai/cli/base.md), [ai.tools](/ai/tools.md), [ai.tools.base](/ai/tools/base.md), [ai.functions](/ai/functions.md), [ai.color](/ai/color.md)