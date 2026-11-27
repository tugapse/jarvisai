## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tool_loader.py** | [tools/tool_loader.py](/tools/tool_loader.py) |

This component is responsible for dynamically discovering, loading, and registering user-defined tools from a specified directory. It iterates over Python files within the `user_tools_dir`, dynamically imports them, and inspects the loaded modules to find classes inheriting from `ToolCategory` or functions decorated as `@tool`.

It acts as a crucial service layer component, bridging the application's core logic with external, user-provided functionality. It integrates discovered tools into the central [ToolRegistry](/ai/tools/tool_registry.md) by registering categories and validating that all functions adhere to the expected contract defined in [ToolCategory](/ai/tools/category.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `load_and_register_user_tools` | Function | Imports all Python files in `user_tools_dir`, registers `ToolCategory` subclasses, and validates loose `@tool` functions against the provided `ToolRegistry`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function scans the `user_tools_dir`, adds it to `sys.path` to facilitate relative imports, and uses `importlib.util` to load each `.py` file as a module. It then uses internal helper functions (`_categories_in`, `_loose_tools`) to introspect the module for tool definitions. Categories are registered via `registry.register_category()`, and any functions not belonging to a category raise a `ToolCategoryError`.
- **Side Effects:** Reads the filesystem (`os.listdir`, `os.path.isdir`), modifies the system path (`sys.path.insert`, `sys.path.remove`), and executes arbitrary code from external files (`spec.loader.exec_module(module)`).
- **Error Handling:** Catches general exceptions during module loading, logging them via `func.log` and re-raising them as an `ImportError`. It specifically checks for and raises `ToolCategoryError` if functions are found that lack a defined category.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `importlib.util`, `inspect`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.tools.category](/ai/tools/category.md).