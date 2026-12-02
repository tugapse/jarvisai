## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **agent_tools** | [ai/tools/agent_tools.py](/ai/tools/agent_tools.py) |

This component serves as a backwards-compatibility shim for older codebases that relied on direct imports of built-in tools. Its primary responsibility is to maintain the functionality of legacy import patterns, allowing existing code to continue referencing tools and configurations as if they were in their original locations.

It acts as a transitional layer within the application architecture. By overriding `sys.modules` to use a custom module type, it redirects access to core functionalities—such as file system operations, search utilities, and web interactions—to their modern, modular implementations found in packages like [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md) and [ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md), while preserving the old API surface.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AVAILABLE_TOOLS` | Dictionary | A dictionary mapping tool names (strings) to their corresponding function objects, containing all built-in tools. |
| `_CompatModule` | Class | A custom module type used to override the `PROJECT_ROOT` attribute for compatibility purposes. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module imports various specific tools from different sub-modules (filesystem, search, shell, web, notify). It then aggregates these functions into the `AVAILABLE_TOOLS` dictionary. Crucially, it replaces the module's type in `sys.modules` with `_CompatModule`, which overrides the `PROJECT_ROOT` attribute to point to the value defined in [ai/tools/base.md](/ai/tools/base.md).
- **Side Effects:** Mutates the global `sys.modules` dictionary to redirect module loading behavior.
- **Error Handling:** None explicitly documented; relies on underlying module implementations for error handling.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `subprocess`, `sys`, `types`
- **Internal:** [ai/tools/base.md](/ai/tools/base.md), [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md), [ai/modules/tools_search/tools.md](/ai/modules/tools_search/tools.md), [ai/modules/tools_shell/tools.md](/ai/modules/tools_shell/tools.md), [ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md), [ai/modules/tools_notify/tools.md](/ai/modules/tools_notify/tools.md)
