# Sessions Router (`ai/modules/server/routers/sessions.py`)

This file exposes RESTful API endpoints for managing saved user sessions, including listing, retrieving content, updating titles, updating content, and deleting sessions.

## Look here to
- How do I list all saved sessions, optionally filtering by a sub-folder?
- Which endpoint handles retrieving the full content of a session given its path?
- How do I update just the title of an existing session?
- Where is the logic to overwrite the entire content of a session?
- How do I delete a specific session file?
- What are the required dependencies for updating or deleting sessions?

## Not here
- The definition of the session structure or update payloads: see [ai/modules/server/schemas.md].
- The core logic for reading/writing session files: see [ai/modules/server/services/session_manager.md].
- The authentication/device checking mechanism: see [ai/modules/server/routers/auth.md].
- How session visibility is determined based on user roles: see [ai/modules/server/services/client_access.md].

## How it works
### Listing Sessions
1. Entry point is `get_sessions`.
2. Retrieves `session_manager` from `request.app.state`. Exits with 500 if not configured.
3. Calls `session_manager.list_sessions(session_folder)`.
4. Calls `_viewer(request)` to get the user context.
5. Filters the returned sessions: only sessions where `who.can_see(s.get("owner"))` is true are kept.
6. Returns the list of visible sessions, stripping the "owner" key.

### Retrieving Session Content
1. Entry point is `get_session_content`.
2. Retrieves `session_manager` from `request.app.state`. Exits with 500 if not configured.
3. Calls `session_manager.load_session(session_path)` to get content.
4. Checks if `_viewer(request).can_see(content.get("owner"))`. If false, raises `SessionNotFoundError` (which maps to 404).
5. Removes the "owner" key from the content.
6. Returns the content dictionary.
7. Catches `SessionNotFoundError` (404), `SessionInvalidPathError` (400), or general exceptions (500).

### Updating Session Title
1. Entry point is `update_session_title`.
2. Retrieves `session_manager` from `request.app.state`. Exits with 500 if not configured.
3. Extracts `session_title` from `payload`. Exits with 400 if missing.
4. Calls `session_manager.update_session_title(session_path, title)`.
5. Returns the result from the manager or maps exceptions to 404/400/500.

### Overwriting Session Content
1. Entry point is `update_session_content`.
2. Retrieves `session_manager` from `request.app.state`. Exits with 500 if not configured.
3. Extracts `session_content` from `payload`. Exits with 400 if missing.
4. Validates `content`: converts list items to dicts if they have `model_dump`, and checks if all items are dicts with "role" and "content".
5. Validates `content`: checks if it's a dict with a "messages" list, or a list of messages.
6. If `payload.session_title` exists, it merges the title into the content dictionary.
7. Calls `session_manager.update_session_content(session_path, content)`.
8. Returns success message or maps exceptions to 404/400/500.

### Deleting Session
1. Entry point is `delete_session`.
2. Retrieves `session_manager` from `request.app.state`. Exits with 500 if not configured.
3. Calls `session_manager.delete_session(session_path)`.
4. Returns success message or maps exceptions to 404/400/500.

## Changing it
### Modifying Session Visibility Logic
1. Locate `get_sessions`.
2. Modify the filtering line: `visible = [s for s in sessions if who.can_see(s.get("owner"))]`.
3. If the visibility rule changes, ensure the logic in [ai/modules/server/services/client_access.py] supports the new criteria.

### Changing Session Content Validation Rules
1. Locate `update_session_content`.
2. Modify the validation checks for `content` (e.g., changing required keys or structure).
3. If the structure changes, update the corresponding schema definition in [ai/modules/server/schemas.py].

### Altering Session Manager Interaction
1. If the underlying session persistence mechanism changes, modify the calls to `session_manager.list_sessions`, `session_manager.load_session`, etc., in this file.
2. Ensure that any custom exceptions raised by the manager (like `SessionInvalidPathError`) are correctly mapped to HTTP status codes (400/404/500).

## Contracts & pitfalls
- The `session_manager` must be correctly injected into `request.app.state` before any endpoint is called, otherwise a 500 error occurs.
- The order of routes matters: `/api/v1/sessions/{session_path:path}` must be defined *after* `/api/v1/sessions/` to prevent the path parameter from swallowing the list endpoint.
- `get_session_content` relies on `_viewer(request).can_see(content.get("owner"))` to enforce access; if this check is bypassed, unauthorized users might read content.
- `update_session_content` requires strict adherence to the structure of `session_content` (dict with 'messages' list, or list of message dicts).

## Configuration
No configuration.
