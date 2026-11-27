## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ToolCatalog** | [agents/tool_catalog.py](/agents/tool_catalog.py) |

This component manages the presentation and categorization of available tools to an AI agent. It abstracts the raw tool registry, grouping tools into logical categories and determining which tools are visible based on whether their categories have been explicitly unlocked by the agent using the `open_tools` mechanism.

It serves as a critical service layer within the agent execution pipeline. It translates the agent's request for tool descriptions into a structured text format, allowing the agent to decide which tools to call, while also managing the state of which tool categories are currently accessible. It interacts heavily with the provided `registry` object to fetch metadata.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `requested_categories` | Function | Parses parameters from a dictionary (`params`) to extract a unique, lowercase list of requested category names from keys like "category", "categories", or "name". |
| `ToolCatalog` | Class | Groups tools by category and renders the `AVAILABLE TOOLS` block based on the current state of open categories. |
| `ToolCatalog.__init__` | Method | Initializes the catalog with a reference to the tool registry object. |
| `ToolCatalog.group` | Method | Takes a list of tool names and separates them into a dictionary of categories and a list of tools not belonging to any category. |
| `ToolCatalog.category_for` | Method | Returns the category name associated with a specific tool name, or `None` if the tool is uncategorized. |
| `ToolCatalog.describe` | Method | Generates the full string representation of the available tools, detailing closed categories, listing loose tools, and showing full descriptions for open categories. |
| `ToolCatalog.open` | Method | Executes the logic for the `open_tools` action, updating the list of open categories based on provided parameters and returning a structured result object. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `ToolCatalog` relies on `group` to partition tools. The `describe` method constructs the output string by first checking for closed categories, then listing loose tools, and finally iterating over opened categories to include their full descriptions, which are retrieved via `self.registry.get_tool_info`. The `open` method uses `requested_categories` to parse input and updates the `open_categories` list in place if new categories are requested.
- **Side Effects:** The `open` method mutates the `open_categories` list passed to it. The `describe` method reads metadata from the `self.registry` object.
- **Error Handling:** `requested_categories` handles various input formats (list, tuple, comma-separated string) and ensures uniqueness. `ToolCatalog.open` checks for missing parameters, unknown categories, and returns a structured dictionary indicating success or failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** None