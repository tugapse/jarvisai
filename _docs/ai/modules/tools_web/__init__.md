## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_web** | [ai/modules/tools_web/__init__.py](/ai/modules/tools_web/__init__.py) |

This component serves as the entry point and configuration hub for web-related tools within the AI module system. Its primary responsibility is to aggregate specific web interaction functions, such as searching the web and reading page content, into a cohesive, manageable set of tools.

It functions as a service provider, exposing a configured `ToolModule` instance that encapsulates the web tools. This allows the main application logic to discover and utilize these capabilities without needing direct knowledge of the underlying implementation details found in [ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Instantiates and returns a configured `ToolModule` object representing the web tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes a list of available tools (`TOOLS`) by importing `web_search` and `web_read` from [ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md). It then uses `ToolModule` from [ai/modules/base_module.md](/ai/modules/base_module.md) to wrap these tools into a discoverable module instance.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_WEB_ENABLED` — Controls whether the web tools are active; defaults to true if not explicitly set to false in `config.json`.

**Module Dependencies:**
- **Standard/External:** None
- **Internal:** [ai/modules/base_module.py](/ai/modules/base_module.md), [ai/modules/tools_web/tools.py](/ai/modules/tools_web/tools.md)
