## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **base** | [tools/base.py](/tools/base.py) |

This module provides the foundational infrastructure for defining and discovering agent tools within the system. It establishes conventions, such as the `@tool` decorator, and offers utility functions for safely locating, resolving, and sanitizing file paths relative to the project root. Its primary responsibility is to abstract away the complexity of tool registration and secure file system interactions.

This component functions as a core utility layer, sitting beneath the specific tool implementations found in modules like `ai.modules.tools_*`. It acts as a central service provider for tool discovery (`collect_tools`) and provides critical path management utilities (`resolve_path`, `sanitize_output_path`) necessary for tools to interact safely with the underlying file system while maintaining context awareness of the project structure defined by `PROJECT_ROOT`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_project_root()` | Function | Returns the current project root directory path. |
| `tool(func: Callable) -> Callable` | Function | Decorator used to mark a function as an agent tool, enabling automatic discovery. |
| `collect_tools(*sources: Any) -> Dict[str, Callable]` | Function | Scans provided sources (modules, callables, or iterables) to find and return all decorated tools as a dictionary mapping name to function. |
| `resolve_path(params: Dict[str, Any]) -> str` | Function | Resolves a path provided in a parameter dictionary (using keys like 'path', 'filepath', or 'location') into an absolute, normalized path, strictly enforcing boundaries within the project root. |
| `sanitize_output_path(full_path: str) -> str` | Function | Converts an absolute system path back into the project-relative `@ROOT` format suitable for LLM consumption, or returns "EXTERNAL_PATH" if outside the project. |
| `ensure_list(input_val: Any) -> List[str]` | Function | Ensures the input value is converted into a list of strings, handling various input types including strings that might represent JSON arrays. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The path resolution logic in `resolve_path` involves a multi-step process: extraction with fallback, resilience checks for complex types, normalization using string replacement, absolute path construction via `os.path.join`, and a final security check using `os.path.realpath` and `os.path.commonpath` to confirm the resolved path remains within the project root. `collect_tools` iterates through sources, checks for the `_is_tool` attribute, and aggregates callable functions.
- **Side Effects:** Reads the current working directory via `os.getcwd()` upon module load to set `PROJECT_ROOT`. `resolve_path` performs filesystem operations (`os.path.realpath`, `os.path.abspath`, `os.path.join`) and raises `PermissionError` upon boundary violation. `sanitize_output_path` performs filesystem operations.
- **Error Handling:** `resolve_path` explicitly raises `PermissionError` if the resolved path falls outside the project boundaries. `sanitize_output_path` uses a broad `try...except` block to catch any filesystem errors and defaults to `@ROOT/unknown`. `ensure_list` uses `try...except` when attempting to parse JSON strings.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `types`, `typing`
- **Internal:** None