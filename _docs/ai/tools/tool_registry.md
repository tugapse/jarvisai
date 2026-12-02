## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ToolRegistry | /ai/tools/tool_registry.py |

This component is responsible for managing the entire lifecycle of available tools within the application. It acts as a centralized registry, allowing functions (tools) to be registered, retrieved, and executed by the AI agent system. By enforcing the Singleton pattern, it ensures that all parts of the application interact with a single, consistent source of truth for available functionalities.

The `ToolRegistry` serves as the core service layer for tool invocation. It integrates tools registered directly or those grouped under specific categories defined in [ai/tools/category.md]. It bridges the gap between the agent's reasoning process and the actual executable code, providing methods like `execute_tool` and `format_tools_for_prompt` to facilitate interaction with the LLM.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ToolRegistry` | Class | Manages the registration, retrieval, and execution of available tools (functions). Implements Singleton pattern. |
| `register_tool(name: str, func_ref: Callable)` | Method | Registers a callable function with a unique name, making it globally visible. |
| `register_category(category: ToolCategory) -> Dict[str, Callable]` | Method | Validates and registers a group of tools belonging to a specific category defined in [ai/tools/category.md]. |
| `unregister_category(name: str)` | Method | Removes a category and all associated tools from the registry. |
| `get_categories() -> Dict[str, ToolCategory]` | Method | Returns a dictionary of all currently registered tool categories. |
| `get_category(name: str) -> Optional[ToolCategory]` | Method | Retrieves a specific tool category by its name. |
| `requires_approval(tool_name: str) -> bool` | Method | Checks if a specific tool requires explicit user approval, referencing logic in [ai/tools/base.md]. |
| `category_of(tool_name: str) -> Optional[str]` | Method | Returns the name of the category a given tool belongs to, or None if it is standalone. |
| `category_tools(name: str) -> list` | Method | Returns a list of names of tools belonging to a specified category, in registration order. |
| `get_tool_info(name: str) -> str` | Method | Retrieves a formatted string containing the name and documentation of a registered tool. |
| `execute_tool(name: str, params: Dict[str, Any]) -> Dict[str, Any]` | Method | Executes a registered tool function using the provided parameters, handling execution errors. |
| `get_all_tools() -> dict` | Method | Returns the complete dictionary mapping all registered tool names to their callable references. |
| `parse_docstring_to_schema(func_name: str, func_ref: Callable) -> dict` | Static Method | Dynamically translates a function's docstring into an LLM-friendly JSON Schema. |
| `format_tools_for_prompt(all_tools: dict) -> str` | Static Method | Constructs the complete system access manual string by converting all registered tools into standardized JSON Schemas. |
| `format_manual_tag(action: dict) -> str` | Static Method | Converts an action dictionary into the specific text format required for tool invocation tags. |
| `as_text(chunk) -> str` | Static Method | Converts a model output chunk (like a function call dict) into its corresponding text representation. |
| `parse_manual_tags(text: str) -> Optional[dict]` | Static Method | Parses raw streaming text to detect and extract structured tool calls using proprietary tags. |
| `get_tool_usage_rule() -> str` | Static Method | Returns the standardized, critical rule set describing how the agent must invoke tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry maintains two primary mappings: one for globally accessible tools (`_tools`) and one for categorized tools (`_categories`). Tool registration involves validation against existing categories to prevent naming conflicts. Parameter coercion (`_coerce_params`) inspects the tool's docstring to infer expected types (integer, boolean) from text inputs, attempting to cast string parameters into native Python types. The `parse_manual_tags` method employs complex regex and state tracking to reliably extract tool calls from unstructured streaming text, supporting both YAML and proprietary tag formats.
- **Side Effects:** The component interacts with external state via logging (`ai/functions.md` via `func.debug` and `func.log`). It does not inherently read/write files or interact with the network, but `execute_tool` delegates execution to the registered function, which may have side effects.
- **Error Handling:** `register_category` explicitly raises `ToolCategoryError` if naming conflicts or tool ownership conflicts are detected. `execute_tool` wraps the execution in a try/except block, returning a standardized failure dictionary if any exception occurs during tool execution.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `inspect`, `json`, `re`, `typing`
- **Internal:** [ai/functions.md], [ai/tools/category.md], [ai/tools/base.md], [ai/agents/response_parser.md]
