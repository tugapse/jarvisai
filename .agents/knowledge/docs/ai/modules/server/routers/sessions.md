# Sessions Router (`src/ai/modules/server/routers/sessions.py`)

This file exposes RESTful API endpoints for managing, retrieving, updating, and deleting saved user sessions via HTTP requests.

## Look here to
- How do I list all saved sessions, optionally filtering by a sub-folder?
- Where is the endpoint to retrieve the content of a specific session path?
- How do I update just the title of an existing session?
- What is the correct payload structure for overwriting an entire session's content?
- How do I delete a session file using its path?

## Not here
- Session management logic (listing, loading, saving): Handled by the session manager ([ai/modules/server/services/session_manager.md](/ai/modules/server/services/session_manager.md)).
- Authentication checks: Handled by the device requirement dependency ([ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md)).
- Data structure definitions: Defined in the schemas ([ai/modules/server/schemas.md](/ai/modules/server/schemas.md)).
- Determining visibility based on user/owner: Handled by the client access viewer ([ai/modules/server/services/client_access.md](/ai/modules/server/services/client_access.md)).

## How it works
### Listing Sessions
1. Request hits `get_sessions` endpoint.
2. Checks `request.app.state.session_manager` for configuration; raises 500 if missing.
3. Calls `session_manager.list_sessions(session_folder)`.
4. Calls `_viewer(request)` to get user context.
5. Filters the returned sessions: only sessions where `who.can_see(s.get("owner"))` is true are kept.
6. Returns the list of visible sessions, excluding the "owner" field.

### Retrieving Session Content
1. Request hits `get_session_content` endpoint with `session_path`.
2. Checks `request.app.state.session_manager` for configuration; raises 500 if missing.
3. Calls `session_manager.load_session(session_path)` to get content.
4. Checks if `_viewer(request).can_see(content.get("owner"))`; raises `SessionNotFoundError` (which maps to 404) if visibility fails.
5. Removes the "owner" field from the content.
6. Returns the content dictionary.

### Updating Session Title
1. Request hits `update_session_title` endpoint, requiring `require_device`.
2. Checks `request.app.state.session_manager` for configuration; raises 500 if missing.
3. Extracts `session_title` from the `payload`. Raises 400 if missing.
4. Calls `session_manager.update_session_title(session_path, title)`.
5. Returns the result from the session manager or maps exceptions (404/400/500).

### Overwriting Session Content
1. Request hits `update_session_content` endpoint, requiring `require_device`.
2. Checks `request.app.state.session_manager` for configuration; raises 500 if missing.
3. Extracts `session_content` from the `payload`. Raises 400 if missing.
4. Validates `content`: if a list, ensures elements are dicts with 'role' and 'content'; if not a list, ensures it's a dict with a 'messages' list.
5. If `payload.session_title` exists, it is merged into the content.
6. Calls `session_manager.update_session_content(session_path, content)`.
7. Returns success message or maps exceptions (404/400/500).

### Deleting Session
1. Request hits `delete_session` endpoint, requiring `require_device`.
2. Checks `request.app.state.session_manager` for configuration; raises 500 if missing.
3. Calls `session_manager.delete_session(session_path)`.
4. Returns success status or maps exceptions (404/400/500).

## Changing it
### Modifying Session Visibility Logic
1. Locate `get_sessions` endpoint.
2. Modify the list comprehension: `visible = [s for s in sessions if who.can_see(s.get("owner"))]`.
3. If visibility logic needs to change, update the `can_see` method in the client access viewer ([ai/modules/server/services/client_access.md](/ai/modules/server/services/client_access.md)).

### Changing Session Content Validation Rules
1. Locate `update_session_content` endpoint.
2. Adjust the validation checks for `content` structure (e.g., changing required keys or types).
3. If the structure changes, update the corresponding schema definition in ([ai/modules/server/schemas.md](/ai/modules/server/schemas.md)).

### Adding a New Session Endpoint
1. Define a new endpoint function using `APIRouter`.
2. Ensure the function accesses `request.app.state.session_manager`.
3. Implement necessary input validation and wrap calls to `session_manager` methods within try/except blocks to raise appropriate `HTTPException`s.

## Contracts & pitfalls
- The `session_manager` must be correctly initialized and attached to `request.app.state` before any endpoint is called, or a 500 error will occur.
- `get_session_content` relies on `_viewer(request).can_see(content.get("owner"))` to enforce access; failure to check this results in unauthorized data exposure.
- The `update_session_content` endpoint strictly enforces that content must either be a dictionary containing a 'messages' list or a list of messages conforming to a specific structure.
- The path parameter `{session_path:path}` is used for all path-based operations, meaning the order of routes matters (e.g., `/title` must be defined before the catch-all path update).

## Configuration
No configuration.
