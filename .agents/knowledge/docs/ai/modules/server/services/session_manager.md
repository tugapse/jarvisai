# SessionManager (`src/ai/modules/server/services/session_manager.py`)

This file manages the persistence and lifecycle operations (load, save, list, delete) for application sessions, which are stored as JSON files within a designated root directory.

## Look here to
- How do I ensure a session path cannot escape the root session directory?
- Where is the logic to list all existing sessions, optionally filtered by a sub-folder?
- What are the specific requirements for the `data` dictionary when calling `save_session`?
- How can I update only the title of an existing session without affecting other content?
- What exceptions should I catch when reading or writing session files?

## Not here
- The definition of the session content structure itself (though it relies on JSON structure).
- The implementation of the logger callback passed to `__init__`.

## How it works
### Listing sessions
1. `list_sessions` determines the `search_root_dir` (either the main root or a sub-folder if `session_folder` is provided).
2. It iterates over all `*.json` files recursively within `search_root_dir` using `rglob`.
3. For each file, it attempts to load the JSON content and extracts metadata (`session_id`, `session_title`, etc.).
4. If JSON decoding fails, it logs the error and skips the file.
5. All collected entries are sorted by file modification time (`st_mtime`) in reverse order (newest first).
6. The function returns only the metadata dictionaries from the sorted entries.

### Loading a session
1. `load_session` calls `_resolve_session_path` to ensure the requested `session_path` is valid and contained within `root_dir`.
2. It checks if the resolved file path exists. If not, it raises `SessionNotFoundError`.
3. It opens and reads the JSON file, loading the content.
4. It adds the `filename` attribute based on the file's relative path to `root_dir`.
5. It returns the complete session content dictionary.

### Saving a session
1. `save_session` calls `_resolve_session_path` to validate the target path.
2. It ensures the parent directory for the resolved file exists using `mkdir(parents=True, exist_ok=True)`.
3. It writes the provided `data` dictionary to the resolved path as formatted JSON.

### Updating session content
1. `update_session_content` calls `_resolve_session_path` and checks for existence.
2. If the input `content` is a list, it loads the existing session, overwrites only the `"messages"` key with the list, and proceeds.
3. It validates that the final `content` is a dictionary and contains a `"messages"` list.
4. It writes the resulting structure back to the file.

### Updating session title
1. `update_session_title` calls `_resolve_session_path` and checks for existence.
2. It reads the existing session data.
3. It updates the `"session_title"` key with the provided `title`.
4. It writes the modified data back to the file.

### Deleting a session
1. `delete_session` calls `_resolve_session_path` to validate the path.
2. It checks for existence; if missing, it raises `SessionNotFoundError`.
3. It calls `resolved_file_path.unlink()` to remove the file.

## Changing it
### Restricting session path traversal
1. Modify `_resolve_session_path` to change the path validation logic if the current `startswith` check is insufficient for security requirements.
2. Ensure any calling code that relies on path safety is updated if the validation logic changes.

### Changing session metadata structure
1. Modify the dictionary construction within `list_sessions` to include or exclude specific keys (e.g., adding a new field like `"session_type"`).
2. Update any code that consumes the output of `list_sessions` to handle the new/removed field.

## Contracts & pitfalls
- `_resolve_session_path` strictly enforces that the resulting file path must start with `self.root_dir` to prevent directory traversal attacks.
- `update_session_content` has specific logic: if the input `content` is a list, it *only* replaces the `"messages"` key in the existing session dictionary; otherwise, it overwrites the entire file.
- `update_session_content` requires the final content to be a dictionary containing a `"messages"` list, or it raises `InvalidPathError`.
- `list_sessions` returns sessions sorted by modification time, newest first.
- Session files must be valid JSON; corruption results in a `SessionError` or is skipped during listing.

## Configuration
No configuration.
