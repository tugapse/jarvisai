## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tool_loader.py** | [ai/tools/tool_loader.py](/ai/tools/tool_loader.py) |

This component is responsible for dynamically discovering, loading, and registering custom tools provided by the user within a specified directory. It scans all Python files in the `user_tools_dir`, dynamically imports them, and inspects the contents to find classes inheriting from `ToolCategory` or functions decorated as tools.

It serves as the primary integration point between external, user-defined tool definitions and the core application's tool registry. It fits into the application's service layer, acting as a loader/plugin mechanism that populates the central tool registry, which is managed by the `ToolRegistry` (referenced via type checking).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `load_and_register_user_tools` | Function | Imports all Python files in `user_tools_dir`, registers discovered `ToolCategory` subclasses and `@tool` functions into the provided `registry`. Raises `ImportError` on loading failure. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function iterates over files in the target directory, dynamically loading each as a module using `importlib.util`. It uses internal helper functions (`_categories_in` and `_loose_tools`) to inspect the loaded module for classes matching `ToolCategory` or functions marked as tools. Categories are registered with the `registry`, and any unbound tools are flagged as errors.
- **Side Effects:** Modifies `sys.path` by temporarily adding and then removing the `user_tools_dir`. It calls `func.log` for logging purposes.
- **Error Handling:** Catches general exceptions during module loading, logs them, and re-raises them as an `ImportError` to signal failure to the caller. It specifically raises `ToolCategoryError` if tools are found that do not belong to any defined category.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `importlib.util`, `inspect`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/tools/category.md](/ai/tools/category.md)
