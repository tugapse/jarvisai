# SessionManager (`src/ai/services/session_manager.py`)

This file is responsible for generating and managing session-specific file paths and timestamps, including logic to resume a "warm" session if it was recently active.

## Look here to
- How to implement session persistence across rapid calls (the 2-stage process).
- Where to find the logic for checking if a session is "warm" (less than 5 minutes old).
- How to generate a new session timestamp if no warm session is found.
- Where the session-specific file paths (chat, thinking log) are constructed.
- How to update the global log filenames based on the active session ID.

## Not here
- The definition of the application configuration structure ([ai/config.md](/ai/config.md)).
- The implementation details of file reading/writing or directory creation ([ai/functions.md](/ai/functions.md) or [ai/services/directory_manager.md](/ai/services/directory_manager.md)).
- The structure of the session ID pointer file itself.

## How it works
### Initializing Session Paths
1. `SessionManager.initialize_session_paths` is called, which instantiates `DirectoryManager` to get the system logs directory.
2. It checks for the existence of `last_session.id` in the logs directory.
3. If the file exists, it reads the `last_id` and checks if the file modification time is less than 300 seconds (5 minutes).
4. If the time difference is less than 300 seconds, `session_timestamp` is set to `last_id` (resuming a warm session).
5. If `session_timestamp` is not set (no warm session), a new timestamp is generated using `datetime.now().strftime("%Y%m%d_%H%M%S")`, and this new ID is written to `last_session.id`.
6. Session paths are constructed: `session_chat_filepath` is created in the "chat" subdirectory; `session_thinking_log_filepath` is created in the "thinking" subdirectory.
7. Global log filenames (`ACTIVE_ERROR_FILENAME`, `SESSION_ERROR_FILENAME`, etc.) are updated using the determined `session_timestamp`.
8. The directory for `SESSION_LOG_FILENAME` is ensured to exist using `os.makedirs`.
9. The resulting dictionary of session paths is returned.

## Changing it
### Adjusting Session Warm Timeout
1. Modify the constant `300` within `SessionManager.initialize_session_paths` to change the session persistence window (currently 5 minutes).
2. If changing the logic to check a different file property, ensure `os.path.getmtime` is still appropriate for the chosen persistence file.

### Changing Log Directory Structure
1. Modify the path construction logic within `SessionManager.initialize_session_paths` where `chat_log_folder` or `think_logs_base_dir` are created, referencing `DirectoryManager` methods.
2. If changing the structure, ensure `func.ensure_directory_exists` is called for the new path segment.

## Contracts & pitfalls
- The session persistence relies on the file modification time (`os.path.getmtime`) of `last_session.id` being accurate.
- The logic assumes that if `last_session.id` exists, it contains a valid, parsable session ID string.
- The system relies on `ai.functions.read_file` and `ai.functions.write_to_file` to correctly handle file I/O for the session ID pointer.
- The creation of global log filenames depends on the `session_timestamp` being successfully generated or resumed.

## Configuration
No configuration.
