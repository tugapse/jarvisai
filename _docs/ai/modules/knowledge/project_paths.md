## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ProjectPaths** | [ai/modules/knowledge/project_paths.py](/ai/modules/knowledge/project_paths.py) |

This component is responsible for translating abstract "knowledge paths"—which are relative to an unknown knowledge generation root—into concrete, absolute project paths prefixed with `@ROOT/`. Its primary function is to resolve these paths against the actual filesystem structure of the running project, ensuring that tools interacting with knowledge can reference files using a consistent, project-relative identifier.

It serves as a critical utility layer within the application's knowledge management subsystem. It interfaces with the project's root determination logic, specifically relying on [ai/tools/base.py](/ai/tools/base.md) to establish the base directory. This allows other components, such as agents, to reliably map abstract knowledge references to physical locations within the codebase.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `project_path(path: str, root: Optional[str] = None) -> Optional[str]` | Function | Resolves a knowledge path string to its absolute `@ROOT/...` project path, or returns `None` if no match is found. It checks the root directory and then iterates through candidate subdirectories. |
| `display_path(path: str, root: Optional[str] = None) -> str` | Function | Attempts to resolve the given path using `project_path`. If resolution fails or an exception occurs, it returns the original knowledge path unchanged. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system maintains internal caches (`_found` and `_subdirs`) protected by a `threading.Lock` to ensure thread-safe path resolution. It first attempts to find the file directly under the provided root. If not found, it iterates through pre-sorted candidate directories (prioritizing `src`, `lib`, etc.) to check for the file within those subdirectories.
- **Side Effects:** Reads the filesystem using `os.listdir`, `os.path.isdir`, and `os.path.isfile`. It also calls `get_project_root` from [ai/tools/base.py](/ai/tools/base.md) to determine the operational root.
- **Error Handling:** The `display_path` function wraps the resolution logic in a `try...except Exception` block, ensuring that if any filesystem or resolution error occurs, the original input path is returned instead of crashing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `typing`
- **Internal:** [ai/tools/base.py](/ai/tools/base.md)
