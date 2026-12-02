## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| tools_shell | /ai/modules/tools_shell/__init__.py |

This component provides the necessary infrastructure to expose shell execution capabilities as a tool within the larger system. Its primary responsibility is to aggregate and register the specific command execution function, `execute_command`, making it available for use by other parts of the application.

It functions as the entry point for the "tools_shell" module, integrating the core execution logic found in [ai/modules/tools_shell/tools.md] into the system's module registry, which is managed by [ai/modules/base_module.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Instantiates and returns a fully configured `ToolModule` for the shell tools, specifying its category and description. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes a list of available tools (`TOOLS`) by importing `execute_command` from [ai/modules/tools_shell/tools.md]. It then uses `ToolModule` from [ai/modules/base_module.md] to wrap these tools into a discoverable module object.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_SHELL_ENABLED` — Controls whether the shell tool is active; defaults to true if not explicitly set to false in `config.json`.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [ai/modules/base_module.md], [ai/modules/tools_shell/tools.md]
