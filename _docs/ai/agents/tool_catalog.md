## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ToolCatalog | /ai/agents/tool_catalog.py |

This component manages the presentation and categorization of tools available to an AI agent. Its primary responsibility is to structure the agent's view of available tools, differentiating between categories that are closed (only showing a summary) and those that are open (showing full tool descriptions). It handles the logic for unlocking these categories via a specific agent command, `open_tools`.

This class serves as a critical interface layer within the agent's decision-making process. It relies on an external `registry` object to fetch detailed tool information and category metadata. It integrates with the agent's prompt generation by determining which tools are visible based on the state of opened categories, which is managed through the `open` method and the `open_tools` command structure.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ToolCatalog` | Class | Groups an agent's allowed tools by category and renders the AVAILABLE TOOLS block. |
| `requested_categories` | Function | Parses parameters from an input dictionary to extract a list of requested category names, handling various input formats (list, string, comma-separated). |
| `ToolCatalog.group` | Method | Separates a list of tool names into categories (mapping category name to list of tools) and tools that belong to no category. |
| `ToolCatalog.category_for` | Method | Retrieves the category name associated with a specific tool name using the registry. |
| `ToolCatalog.describe` | Method | Generates the complete string representation of the available tools block, showing closed categories summarized and open categories in full detail. |
| `ToolCatalog.open` | Method | Executes the `open_tools` action, updating the set of open categories based on provided parameters and returning a structured result. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `describe` method first groups tools using `group`. It then iterates through the categories, rendering closed categories with a summary description retrieved from the registry. For open categories, it renders the full tool information, including any extra descriptions provided by the category object. The `open` method parses input parameters to determine which categories should be added to the running list of open categories.
- **Side Effects:** None. The component operates purely on input parameters and the state provided by the injected `registry` object.
- **Error Handling:** The `open` method explicitly checks for missing parameters and unknown categories, returning a structured dictionary indicating `FAILED` status along with error messages.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** None
