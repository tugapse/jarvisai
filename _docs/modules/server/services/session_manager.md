## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionManager | [modules/server/services/session_manager.py](/modules/server/services/session_manager.py) |

This component is responsible for managing the complete lifecycle of application sessions. It provides robust mechanisms to load, save, list, and delete sessions, treating each session as a self-contained JSON file within a designated root directory. It enforces strict path validation to prevent unauthorized file system traversal.

As a core service, `SessionManager` acts as the persistence layer for session state. It interfaces with the file system to manage session data, allowing other parts of the application to interact with sessions without needing direct file I/O knowledge, thereby abstracting persistence concerns.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| SessionError | Class | Base exception for session-related errors. |
| SessionNotFoundError | Class | Raised when a requested session file does not exist. |
| InvalidPathError | Class | Raised when a provided path would escape the root session directory. |
| SessionAccessError | Class | Raised on generic access/IO errors while handling sessions. |
| SessionManager | Class | Manages the lifecycle of application sessions. |
| SessionManager.__init__ | Method | Initializes the manager with a root directory and an optional logger. |
| SessionManager.list_sessions | Method | Lists all sessions (metadata) under the root directory, optionally filtered by a sub-folder. |
| SessionManager.load_session | Method | Loads a single session by its path, returning its full content. |
| SessionManager.save_session | Method | Saves or overwrites a session file with the provided data. |
| SessionManager.update_session_content | Method | Overwrites the entire session content with new data, handling specific logic for message lists. |
| SessionManager.update_session_title | Method | Updates only the `session_title` field within an existing session file. |
| SessionManager.delete_session | Method | Deletes a specific session file identified by its path. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `SessionManager` uses `pathlib.Path` extensively to construct and validate file paths relative to a configured `root_dir`. Path security is enforced via `_resolve_session_path`, which verifies that the resolved absolute path remains within the bounds of the `root_dir` before any file operation proceeds. Session listing uses `rglob` to recursively find all `.json` files and parses their content to extract metadata.
- **Side Effects:** Reads and writes to the filesystem (using `open`, `Path.exists()`, `Path.unlink()`). It also calls an optional logger callback if provided.
- **Error Handling:** It implements specific exception hierarchies (`SessionError`, `SessionNotFoundError`, `InvalidPathError`, `SessionAccessError`). File reading handles `json.JSONDecodeError` by logging and skipping corrupted files during listing, while loading/saving operations propagate specific errors based on the failure type.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `pathlib`, `typing`, `json`
- **Internal:** None