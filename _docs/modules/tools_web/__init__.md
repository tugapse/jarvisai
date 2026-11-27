## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_web** | [modules/tools_web/__init__.py](/modules/tools_web/__init__.py) |

This component is responsible for aggregating and exposing the web-related tools within the system. Its primary function is to define the collection of available web functionalities, specifically web searching and web page reading, and to provide a standardized interface for the application to access them.

It acts as the entry point and factory for the web toolset within the broader service architecture. By wrapping the specific tools (`web_search`, `web_read`) into a `ToolModule`, it allows the main application logic to discover and utilize these capabilities uniformly, as defined by the [ToolModule](/ai/modules/base_module.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TOOLS` | List | A list containing the specific web tools: `web_search` and `web_read`. |
| `create_module()` | Function | Constructs and returns a fully configured `ToolModule` instance for the web tools, specifying its name, the list of tools, and its category/description. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes by importing specific tool implementations (`web_search`, `web_read`) from its local `tools` submodule. It then uses the `create_module` function to package these tools into a `ToolModule` object, which encapsulates metadata like the category ("web") and a descriptive summary.
- **Side Effects:** None. The code performs imports and object instantiation based on defined structures.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_WEB_ENABLED` — Controls whether the web tools are active. If set to `false`, the tools are disabled.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [ai.modules.base_module.ToolModule](/ai/modules/base_module.md)
- **Internal:** `ai.modules.tools_web.tools` (Unmapped internal import)