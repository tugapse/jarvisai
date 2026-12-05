# SessionManager (`src/ai/modules/server/services/session_manager.py`)

This file manages the lifecycle (loading, saving, listing, deleting) of application sessions, which are persisted as JSON files within a designated root directory.

## Look here to
- How do I ensure a session path cannot escape the root session directory?
- What is the correct flow for listing all sessions, optionally filtered by a sub-folder?
- How do I update only the title of an existing session without affecting other data?
- What exceptions should I expect when loading or saving session files?
- Where is the logic to handle a bare list of messages when calling `update_session_content`?

## Not here
- The core logic for session data structure validation (beyond JSON structure).
- The definition of the logger callback interface (it is assumed to be callable).

## How it works
### Listing sessions
1. `list_sessions` determines the `search_root_dir` (either `self.root_dir` or `self.root_dir / session_folder`).
2. It iterates over all `*.json` files recursively (`rglob`) in the `search_root_dir`.
3. For each file, it attempts to load the JSON content and extracts metadata (`session_id`, `session_title`, etc.).
4. If JSON decoding fails, it logs the error and skips the file.
5. The collected entries are sorted by file modification time (`st_mtime`), newest first.
6. The function returns only the metadata dictionaries.

### Loading a session
1. `load_session` calls `_resolve_session_path` to ensure the path is safe and absolute.
2. It checks if the resolved path exists and is a file; otherwise, it raises `SessionNotFoundError`.
3. It opens and loads the JSON content.
4. It appends the calculated `filename` relative to `self.root_dir` to the content.
5. It returns the full session dictionary.

### Saving a session
1. `save_session` calls `_resolve_session_path` to validate the target path.
2. It ensures the parent directory exists (`resolved_file_path.parent.mkdir(parents=True, exist_ok=True)`).
3. It writes the provided `data` dictionary to the resolved path as formatted JSON.

### Updating session content
1. `update_session_content` calls `_resolve_session_path` and checks for existence.
2. If the input `content` is a list, it reads the existing session, sets the `messages` key to the input list, and proceeds with saving.
3. If the input is not a dictionary or lacks a `messages` list, it raises `InvalidPathError`.
4. It writes the resulting content back to the file.

### Updating session title
1. `update_session_title` calls `_resolve_session_path` and checks for existence.
2. It reads the existing session data.
3. It updates the `session_title` key in the loaded data.
4. It writes the modified data back to the file.

### Deleting a session
1. `delete_session` calls `_resolve_session_path` to validate the target path.
2. It checks for existence; otherwise, it raises `SessionNotFoundError`.
3. It calls `resolved_file_path.unlink()` to remove the file.

## Changing it
### Restricting session directory traversal
1. Modify `_resolve_session_path` to change the path validation logic if stricter checks are needed beyond `str(resolved).startswith(str(self.root_dir))`.
2. Update error handling in `_resolve_session_path` if a different exception type should be raised on traversal attempts.

### Changing session metadata fields
1. Modify the dictionary construction within `list_sessions` to include or exclude specific keys from the returned metadata dictionary.
2. Update the logic in `load_session` if the structure of the expected session data changes.

## Contracts & pitfalls
- `_resolve_session_path` strictly enforces that any resolved path must start with `self.root_dir` to prevent directory traversal attacks.
- `list_sessions` relies on `rglob("*.json")` to find all sessions; if session files are stored elsewhere, this needs adjustment.
- `update_session_content` has specific logic: if the input is a list, it *only* updates the `messages` field, preserving other fields like `session_title`.
- `update_session_content` requires the input to be either a dict with a `messages` list, or a bare list of messages.
- `load_session` and `save_session` rely on the session data being valid JSON; corruption raises `SessionError` or `SessionAccessError`.

## Configuration
No configuration.
