## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **project_paths** | [modules/knowledge/project_paths.py](/modules/knowledge/project_paths.py) |

This component is responsible for resolving abstract "knowledge paths"—which are relative to the knowledge generation root—into concrete, absolute file paths within the current project structure. It provides a mechanism to map these abstract references to the actual location of files, typically prefixed with `@ROOT/`.

It functions as a path resolution utility, acting as a bridge between knowledge artifacts (which use relative paths) and the filesystem tools used by agents. It integrates with the project's root determination logic, relying on functions like those found in [ai.tools.base](/ai/tools/base.md) to establish the correct base directory for resolution.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `project_path(path: str, root: Optional[str] = None) -> Optional[str]` | Function | Resolves a knowledge path string to its absolute project path format (`@ROOT/...`). It checks the direct path and then iterates through candidate subdirectories (like 'src' or 'lib') to find a match. |
| `display_path(path: str, root: Optional[str] = None) -> str` | Function | Attempts to resolve the provided path using `project_path`. If resolution succeeds, it returns the project path; otherwise, it returns the original knowledge path unchanged. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system maintains internal caches (`_found` and `_subdirs`) protected by a `threading.Lock` to ensure thread-safe path lookups. Path resolution prioritizes checking the file directly under the root, and if that fails, it iterates through pre-sorted candidate directories (`_PREFERRED`) to check for the file within those subdirectories.
- **Side Effects:** Reads the filesystem via `os.listdir`, `os.path.isdir`, and `os.path.isfile`. It mutates the global state dictionaries `_found` and `_subdirs` upon successful path discovery.
- **Error Handling:** `display_path` wraps the resolution logic in a `try...except Exception` block, ensuring that if any error occurs during path resolution, the original input path is returned instead of crashing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `typing`
- **Internal:** [ai.tools.base](/ai/tools/base.md)