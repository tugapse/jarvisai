## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools** | [ai/cli/tools.py](/ai/cli/tools.py) |

This component provides the command-line interface functionality for managing user-defined agent tools. Its primary responsibility is to allow users to scaffold new, ready-to-load Python files that adhere to the established tool structure within the application. It handles the parsing of user input to generate the necessary boilerplate code for a new tool.

This module acts as a CLI utility layer, interfacing with the core application logic to manage file system operations related to tool creation. It utilizes functions from [ai/functions.md](/ai/functions.md) and relies on the structure defined in [ai/tools/category.md](/ai/tools/category.md) to ensure generated tools are correctly integrated into the agent pipeline.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the 'tools' command group with the main command parser, setting up subcommands like 'create'. |
| `add_legacy` | Function | Adds a legacy command-line argument (`--create-tool`) to a parser object. |
| `tool_base_name` | Function | Sanitizes a raw string input to produce a valid, filesystem-safe base name suitable for a tool file. |
| `build_tool_skeleton` | Function | Generates the complete Python source code string for a new tool, including necessary imports and class definitions. |
| `create_tool` | Function | The main handler function that orchestrates the creation of the tool skeleton file on disk based on CLI arguments. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `create_tool` function first sanitizes the input name using `tool_base_name`. It then determines the appropriate category and class name based on the input. Finally, it calls `build_tool_skeleton` to generate the content, which is then written to a file path determined by `directory_manager.get_user_tools_directory()`.
- **Side Effects:** Writes to the filesystem (creating `.py` files in the user tools directory) and interacts with standard output/error streams via functions in [ai/functions.md](/ai/functions.md).
- **Error Handling:** Catches exceptions during file writing and reports them. It explicitly checks if the tool name is empty or if the target file already exists, exiting with an error code (`sys.exit(1)`) if validation fails.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `os`, `sys`
- **Internal:** [ai/cli/base.md](/ai/cli/base.md), [ai/functions.md](/ai/functions.md), [ai/color.md](/ai/color.md), [ai/tools/base.py](/ai/tools/base.py), [ai/tools/category.md](/ai/tools/category.md)
