## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **sessions.py** | [ai/modules/server/routers/sessions.py](/ai/modules/server/routers/sessions.py) |

This component defines the API endpoints responsible for managing user sessions within the application. It exposes CRUD-like operations for retrieving, updating, and deleting saved session data, allowing clients to interact with persistent session states via HTTP requests.

It functions as a primary routing layer within the server architecture. It relies heavily on the `SessionManager` service, located in [ai/modules/server/services/session_manager.md], to handle the underlying file I/O and business logic, while utilizing the `ClientAccess` module in [ai/modules/server/services/client_access.md] to enforce visibility rules based on the authenticated user.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_sessions` | Function | Retrieves a list of saved sessions, optionally filtered by a sub-folder. |
| `get_session_content` | Function | Retrieves the full content of a specific session identified by its path. |
| `update_session_title` | Function | Updates only the title metadata for a specified session path, requiring device authentication. |
| `update_session_content` | Function | Overwrites the entire content of a specified session path, requiring device authentication. |
| `delete_session` | Function | Deletes a specific session file identified by its path, requiring device authentication. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The functions primarily act as request handlers, extracting necessary data (path, payload) from the FastAPI request context. They delegate the core operations (listing, loading, updating, deleting) to the injected `session_manager`. Visibility checks are performed using the `_viewer` from `client_access`.
- **Side Effects:** Interacts with the filesystem via the `session_manager` service (reading/writing session files). It also relies on the `Request` object to access application state and authentication context.
- **Error Handling:** Catches specific exceptions from the session manager (`SessionNotFoundError`, `SessionInvalidPathError`) and translates them into appropriate HTTP error responses (404, 400). General exceptions are caught and returned as 500 errors.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `fastapi`, `typing`
- **Internal:** [ai/modules/server/routers/auth.md] (via `require_device`), [ai/modules/server/schemas.md] (via `UpdateSessionRequest`), [ai/modules/server/services/session_manager.md] (via `SessionNotFoundError`, `SessionInvalidPathError`), [ai/modules/server/services/client_access.md] (via `viewer`).
