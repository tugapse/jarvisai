## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_search** | [modules/tools_search/__init__.py](/modules/tools_search/__init__.py) |

This component provides the entry point and configuration for the project's search tools. Its primary responsibility is to aggregate specific search functionalities, such as `smart_search` and `grep_file`, into a cohesive, callable set of tools that the main application logic can utilize. It defines the structure for how these tools are presented to the system.

Architecturally, this module functions as a service provider layer. It instantiates and exposes the `ToolModule` object, which encapsulates the collection of search capabilities. This allows higher-level components, such as the core execution engine, to interact with searching functionality through a standardized interface defined by [ai.modules.base_module.ToolModule](/ai/modules/base_module.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Constructs and returns a fully configured `ToolModule` instance for the search tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module initializes a list named `TOOLS` containing references to the specific search functions (`smart_search`, `grep_file`). The `create_module` function then packages these tools into a `ToolModule` instance, assigning it the name "tools_search", the category "search", and a descriptive summary.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_SEARCH_ENABLED` — A boolean flag in `config.json` that controls whether the search tools are active or disabled within the system.

**Module Dependencies:**
- **Standard/External:** None
- **Internal:** [ai.modules.base_module.ToolModule](/ai/modules/base_module.md)
- **Internal:** [ai.modules.tools_search.tools.smart_search](/ai/modules/tools_search/tools.md)
- **Internal:** [ai.modules.tools_search.tools.grep_file](/ai/modules/tools_search/tools.md)