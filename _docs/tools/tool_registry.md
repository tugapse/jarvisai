## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ToolRegistry** | [tools/tool_registry.py](/tools/tool_registry.py) |

This component is responsible for centralizing the management of all callable functions (tools) available to the AI agent. It implements the Singleton pattern to ensure a single, consistent registry instance exists across the application, providing a unified access point for tool registration, retrieval, and execution.

It acts as a core service layer within the application architecture. It interfaces with other components like [ai.functions](/ai/functions.md) for logging and relies on [ai.tools.category.ToolCategory](/ai/tools/category.md) for structured registration of tool groups.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ToolRegistry` | Class | Manages the registration, retrieval, and execution of available tools. |
| `register_tool(name: str, func_ref: Callable)` | Method | Registers a callable function with a unique name, making it globally available. |
| `register_category(category: ToolCategory) -> Dict[str, Callable]` | Method | Validates and registers a group of tools defined within a `ToolCategory`, ensuring no naming conflicts exist. |
| `unregister_category(name: str) -> None` | Method | Removes a registered tool category and all associated tools from the registry. |
| `get_categories() -> Dict[str, ToolCategory]` | Method | Returns a dictionary containing all currently registered `ToolCategory` objects. |
| `get_category(name: str) -> Optional[ToolCategory]` | Method | Retrieves a specific `ToolCategory` by its registered name. |
| `category_of(tool_name: str) -> Optional[str]` | Method | Returns the name of the category a specific tool belongs to, or `None` if it is standalone. |
| `category_tools(name: str) -> list` | Method | Returns a list of names of all tools belonging to a specified category. |
| `get_tool_info(name: str) -> str` | Method | Retrieves a formatted string containing the name and documentation of a registered tool. |
| `execute_tool(name: str, params: Dict[str, Any]) -> Dict[str, Any]` | Method | Executes a registered tool function using the provided parameters, handling execution errors. |
| `get_all_tools() -> dict` | Method | Returns the complete dictionary mapping all registered tool names to their callable references. |
| `format_tools_for_prompt(all_tools: dict) -> str` | Static Method | Constructs a standardized, readable string manual from all registered tools, suitable for inclusion in an LLM system prompt. |
| `format_manual_tag(action: dict) -> str` | Static Method | Converts a structured action dictionary into a proprietary text tag format for streaming communication. |
| `as_text(chunk) -> str` | Static Method | Converts a model output chunk (e.g., a function call dict) into its corresponding text representation. |
| `parse_manual_tags(text: str) -> Optional[dict]` | Static Method | Parses raw streaming text to reliably extract tool calls using proprietary or standardized tag patterns. |
| `get_tool_usage_rule() -> str` | Static Method | Returns the standardized, critical rule set defining how the AI agent must invoke tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry maintains internal dictionaries (`_tools`, `_categories`, `_tool_category`) to track tools and their categorical ownership. Tool execution involves parameter coercion via `_coerce_params`, which attempts to convert string inputs from the LLM into native Python types (integer, boolean) based on schema inferred from the docstring. Tool documentation is dynamically converted into JSON Schema using `parse_docstring_to_schema`.
- **Side Effects:** Mutates internal state (`_tools`, `_categories`, `_tool_category`) upon registration or unregistration. It calls `ai.functions.debug` and `ai.functions.log` for logging purposes.
- **Error Handling:** Raises `ToolCategoryError` during category registration if naming conflicts or tool ownership conflicts are detected. `execute_tool` catches generic `Exception` during execution, returning a structured failure dictionary. `parse_manual_tags` includes complex fallback logic, attempting YAML parsing and falling back to returning a raw argument dictionary if parsing fails.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `inspect`, `json`, `re`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.tools.category.ToolCategory](/ai/tools/category.md), [ai.tools.category.ToolCategoryError](/ai/tools/category.md)