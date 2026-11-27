## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ToolCategory** | [tools/category.py](/tools/category.py) |

This component defines the contract for grouping related agent tools, known as `ToolCategory`. Its primary responsibility is to enforce a standardized structure for tool sets, ensuring that agents can first discover categories by name and a brief description before being exposed to the full set of available functions. This mechanism manages the complexity of tool discovery by providing a tiered access model.

This file acts as a core service layer component within the agent framework. It dictates how tools are registered and validated against the `ToolRegistry` (implied dependency), ensuring that any implementation of `ToolCategory` adheres to strict naming, documentation, and functional requirements before being usable by the agent logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ToolCategoryError` | Class | Custom exception raised when a category or its contained tools violate the `ToolCategory` contract. |
| `ToolCategory` | Class | Abstract base class defining the interface for a named group of agent tools. Requires implementation of `get_category_tools()`. |
| `tool_name` | Function | Extracts the name attribute from a callable function object. |
| `_has_named_params` | Function | Checks if a given function signature contains named parameters beyond positional/keyword arguments. |
| `validate_category` | Function | Validates a `ToolCategory` instance against all defined contract rules, returning a dictionary mapping tool names to their callable functions. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system relies on `validate_category` to perform deep introspection on a `ToolCategory` instance. This involves checking name format against `CATEGORY_NAME_RE`, verifying the presence and length of `description`, and iterating through the results of `get_category_tools()`. For each tool, it verifies it is callable, marked with `_is_tool`, possesses a docstring, and adheres to parameter documentation standards using `inspect.signature`.
- **Side Effects:** None. The component performs static analysis and validation on provided objects.
- **Error Handling:** Raises `ToolCategoryError` if any validation rule is violated, providing specific context about the failing category or tool.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `abc`, `typing`, `inspect`
- **Internal:** None found in the MANIFEST.