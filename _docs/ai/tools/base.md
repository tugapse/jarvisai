## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Base Tool Utilities** | [ai/tools/base.py](/ai/tools/base.py) |

This component provides the foundational utilities necessary for defining, discovering, and safely interacting with agent tools within the system. It establishes the core mechanism for marking functions as discoverable tools using the `@tool` decorator and includes crucial path resolution logic to ensure that tool operations remain strictly contained within the project boundaries.

It serves as a central utility layer, acting as the registration and safety gatekeeper for all specialized tools implemented in other modules. It interfaces with the broader architecture by providing standardized methods for path manipulation, allowing tools to reference project resources reliably, while also facilitating the collection of all available tools across different parts of the application via `collect_tools`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_project_root()` | Function | Returns the current working directory, which is defined as the project root. |
| `tool(func: Optional[Callable] = None, *, hil: bool = False)` | Decorator | Marks a function as an agent tool. If `hil=True`, the tool is flagged to require human-in-the-loop approval before execution. |
| `tool_requires_approval(fn: Callable, category=None)` | Function | Checks if a given function requires user approval based on its internal flags or associated category metadata. |
| `collect_tools(*sources: Any)` | Function | Iterates over provided modules, callables, or iterables to discover and return a dictionary of all functions decorated as tools. |
| `resolve_path(params: Dict[str, Any])` | Function | Safely resolves a path string provided in parameters (using keys like 'path', 'filepath', or 'location') into an absolute, normalized path, enforcing boundaries against accessing external files. |
| `sanitize_output_path(full_path: str)` | Function | Converts an absolute system path back into the project-relative `@ROOT` format suitable for LLM consumption, or returns "EXTERNAL_PATH" if the path is outside the project. |
| `ensure_list(input_val: Any)` | Function | Ensures that an input value is converted into a list of strings, handling various input types including JSON strings. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component implements path resolution by first extracting raw path information, then performing resilience checks for complex inputs (lists/dicts), normalizing the path relative to the project root, and finally validating that the resolved path remains within the project's real path boundaries. Tool discovery relies on inspecting function attributes (`_is_tool`, `_hil`).
- **Side Effects:** The `resolve_path` function interacts with the filesystem via `os.path.realpath` and `os.path.abspath` to perform security checks and path normalization. `get_project_root` relies on `os.getcwd()`.
- **Error Handling:** `resolve_path` explicitly raises a `PermissionError` if the resolved path attempts to access outside the project boundaries. `sanitize_output_path` uses a general `try...except` block to handle potential filesystem errors during path conversion.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `typing`
- **Internal:** [ai/__init__.md](/ai/__init__.md), [ai/modules/__init__.md](/ai/modules/__init__.md), [ai/tools/__init__.md](/ai/tools/__init__.md)
