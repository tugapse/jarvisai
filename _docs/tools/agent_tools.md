## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **agent_tools.py** | [tools/agent_tools.py](/tools/agent_tools.py) |

This module serves as a backwards-compatibility shim for older codebases that relied on direct imports of built-in tools from `ai.tools.agent_tools`. Its primary responsibility is to maintain compatibility by re-exporting the original tool functions, the `AVAILABLE_TOOLS` dictionary, and the `PROJECT_ROOT` attribute from the legacy location.

Architecturally, this component acts as a bridge layer. It imports the actual, modern tool implementations from specific application modules like [ai.modules.tools_filesystem.tools](/ai/modules/tools_filesystem/tools.md), [ai.modules.tools_search.tools](/ai/modules/tools_search/tools.md), and [ai.modules.tools_shell.tools](/ai/modules/tools_shell/tools.md). It then wraps these into a structure that mimics the old API, ensuring that legacy code continues to function without modification.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AVAILABLE_TOOLS` | Dictionary | A dictionary mapping tool names (strings) to their corresponding function objects, containing all built-in tools. |
| `_CompatModule` | Class | A custom module type used to override `sys.modules[__name__]` to ensure that reads/writes to `PROJECT_ROOT` are correctly forwarded to `ai.tools.base.PROJECT_ROOT`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module imports specific tool functions from various sub-modules. It then populates the `AVAILABLE_TOOLS` dictionary by iterating over these imported functions. Furthermore, it dynamically modifies the module's type in `sys.modules` to use `_CompatModule`, allowing the `PROJECT_ROOT` property to proxy calls to the base implementation.
- **Side Effects:** Reads/writes to the filesystem are performed indirectly via the imported tools (e.g., `read_file`, `write_file`). It also spawns processes indirectly via `execute_command`. It mutates the global state of `sys.modules` by replacing the module's class type.
- **Error Handling:** No explicit exception handling is documented within this shim file; errors from the underlying tool calls will propagate up.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `subprocess`, `sys`, `types`
- **Internal:** [ai.tools.base](/ai/tools/base.md), [ai.modules.tools_filesystem.tools](/ai/modules/tools_filesystem/tools.md), [ai.modules.tools_search.tools](/ai/modules/tools_search/tools.md), [ai.modules.tools_shell.tools](/ai/modules/tools_shell/tools.md), [ai.modules.tools_web.tools](/ai/modules/tools_web/tools.md), [ai.modules.tools_notify.tools](/ai/modules/tools_notify/tools.md)