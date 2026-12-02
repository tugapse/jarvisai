## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionManager | /ai/modules/server/services/session_manager.py |

This component is responsible for managing the entire lifecycle of application sessions. It provides functionality to load, save, list, and delete sessions, which are persisted as JSON files within a designated root directory. The primary goal is to offer a robust, file-system-backed mechanism for state persistence that is safe from arbitrary directory traversal attacks.

The `SessionManager` acts as a core service layer component within the application architecture. It abstracts the low-level file I/O operations, ensuring that all session interactions are mediated through controlled methods. It relies on the `Path` object from the standard library for path manipulation and interacts with the application's logging mechanism if one is provided, fitting into the service layer responsible for state management, distinct from the core business logic found in components like [__init__.md](/__init__.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SessionManager` | Class | Manages the lifecycle of application sessions, allowing for loading, saving, listing, and deleting sessions stored as JSON files within a designated root directory. |
| `list_sessions` | Method | List all sessions (metadata) under the root directory. Optionally filter by a sub-folder. |
| `load_session` | Method | Load a single session by its path. |
| `save_session` | Method | Save (or overwrite) a session file with the provided data. |
| `update_session_content` | Method | Overwrite the entire session content with the provided dict. |
| `update_session_title` | Method | Update only the session title field inside the JSON. |
| `delete_session` | Method | Delete a specific session file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The manager uses `pathlib.Path` to construct and resolve session file paths, rigorously checking that resolved paths remain within the configured `root_dir` to prevent path traversal. Session listing involves recursively globbing for `.json` files, loading their contents, and extracting key metadata fields. Saving and updating involve serializing Python dictionaries to JSON format using `json.dump`.
- **Side Effects:** Reads from and writes to the filesystem (JSON files). It also calls an optional logger callback.
- **Error Handling:** Explicitly raises custom exceptions: `SessionNotFoundError` when a requested file is missing, `InvalidPathError` when path traversal is attempted, `SessionAccessError` for general IO failures, and `SessionError` for JSON decoding issues.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `pathlib`, `typing`, `json`
- **Internal:** [__init__.md](/__init__.md)
