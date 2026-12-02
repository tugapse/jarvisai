## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools_search** | [ai/modules/tools_search/__init__.py](/ai/modules/tools_search/__init__.py) |

This component provides the interface for project-wide and file-specific search functionalities. Its primary responsibility is to aggregate and expose various search tools, such as smart content indexing and simple grep operations, making them available to the main application logic.

It functions as a module factory within the application's service layer. It instantiates and registers the search capabilities by utilizing the base module structure defined in [ai/modules/base_module.md], allowing the core system to discover and execute search operations via the `tools_search` module.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_module()` | Function | Instantiates and returns a configured `ToolModule` instance for the search tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module defines a list, `TOOLS`, containing references to specific search functions (`smart_search`, `grep_file`) imported from [ai/modules/tools_search/tools.md]. The `create_module` function wraps these tools into a `ToolModule` object, providing metadata like category and description.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TOOLS_SEARCH_ENABLED` — Controls whether the search tools are active; defaults to true if not explicitly set to false in `config.json`.

**Module Dependencies:**
- **Standard/External:** None.
- **Internal:** [ai/modules/base_module.md]
- **Internal:** [ai/modules/tools_search/tools.md]
