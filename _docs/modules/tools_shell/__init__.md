## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_shell** | [modules/tools_shell/__init__.py](/modules/tools_shell/__init__.py) |

This component provides the interface for executing non-interactive shell commands within the project environment. Its primary responsibility is to wrap the command execution logic, making it available as a standardized tool within the system's capabilities. It is designed to handle tasks such as running tests, performing builds, interacting with Git, or executing custom scripts without requiring interactive user input.

This module functions as a service provider within the application architecture. It registers the `execute_command` function, imported from [ai.modules.tools_shell.tools](/ai/modules/tools_shell/tools.md), into a `ToolModule`. This allows the core system to discover and utilize shell execution capabilities when needed, integrating it alongside other defined tools like those found in [ai.modules.base_module](/ai/modules/base_module.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Constructs and returns a fully configured `ToolModule` instance for the shell tools, specifying its name, available tools, and category. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes a list of available tools (`TOOLS`) containing the `execute_command` function. The `create_module` function then bundles this list into a `ToolModule` instance, providing metadata such as the tool's description and category.
- **Side Effects:** Spawns processes (via the underlying `execute_command` function, which is not detailed here but is implied by its purpose).
- **Error Handling:** None explicitly documented in this file.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_SHELL_ENABLED` — A boolean flag in `config.json` that controls whether the shell tool is active or disabled.

**Module Dependencies:**
- **Standard/External:** None
- **Internal:** [ai.modules.base_module](/ai/modules/base_module.md)