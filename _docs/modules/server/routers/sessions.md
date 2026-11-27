## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **sessions.py** | [modules/server/routers/sessions.py](/modules/server/routers/sessions.py) |

This component provides the API endpoints for managing user sessions, allowing clients to retrieve, view, update, and delete saved session data. Its primary responsibility is to act as the routing layer for session-related CRUD operations, abstracting the underlying session management logic.

This router fits into the application's controller layer, handling HTTP requests and coordinating actions with the [SessionManager](/ai/modules/server/services/session_manager.md). It relies on authentication checks provided by [require_device](/ai/modules/server/routers/auth.md) and uses schemas from [UpdateSessionRequest](/ai/modules/server/schemas.md) to validate incoming data.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_sessions` | Function | Retrieves a list of saved sessions, optionally filtered by a sub-folder. Raises HTTPException on configuration or loading failure. |
| `get_session_content` | Function | Retrieves the content of a specific session identified by its path. Raises HTTPException for not found (404), invalid path (400), or loading errors (500). |
| `update_session_title` | Function | Updates only the title of a specified session path, requiring device authentication. |
| `update_session_content` | Function | Overwrites the entire content of a specified session path, requiring device authentication. |
| `delete_session` | Function | Deletes a specific session file identified by its path, requiring device authentication. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The endpoints first check for the presence of `session_manager` in `request.app.state`. They then delegate core operations (listing, loading, updating, deleting) to the `session_manager` service. Access control is enforced by checking viewer permissions (`_viewer(request).can_see(...)`) before returning sensitive data. Data validation for updates is performed by inspecting the `UpdateSessionRequest` payload.
- **Side Effects:** Reads/writes to the filesystem are performed indirectly via the `session_manager` service methods (`list_sessions`, `load_session`, `update_session_content`, `delete_session`).
- **Error Handling:** Extensive use of `try...except` blocks catches specific exceptions (`SessionNotFoundError`, `SessionInvalidPathError`) from the service layer and translates them into appropriate HTTP status codes (404, 400) via `HTTPException`. Unforeseen errors are caught and mapped to 500.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `fastapi`, `typing`
- **Internal:** [APIRouter](/ai/modules/server/routers/routers.md), [Depends](/ai/modules/server/routers/routers.md), [HTTPException](/ai/modules/server/routers/routers.md), [Request](/ai/modules/server/routers/routers.md), [require_device](/ai/modules/server/routers/auth.md), [UpdateSessionRequest](/ai/modules/server/schemas.md), [SessionInvalidPathError](/ai/modules/server/services/session_manager.md), [SessionNotFoundError](/ai/modules/server/services/session_manager.md), [session_manager](/ai/modules/server/services/session_manager.md), [viewer](/ai/modules/server/services/client_access.md)