# SessionManager (`ai/services/session_manager.py`)

This file is responsible for generating unique, time-stamped session identifiers and ensuring the necessary directory and file paths for session logs and chat history exist.

## Look here to
- How do I check if a session is "warm" to reuse its ID?
- Where are the paths for `chat_history_{session_timestamp}.json` and `llm_thinking_{session_timestamp}.log` created?
- How is the session ID persisted across rapid sequential calls?
- What are the final log file names set for the active and session logs?

## Not here
- The definition of `ProgramConfig` and `ProgramSetting` is in [ai/config.md](/ai/config.md).
- The core file reading/writing operations are handled by [ai/functions.md](/ai/functions.md).
- Directory structure management is delegated to [ai/services/directory_manager.py](/ai/services/directory_manager.md).

## How it works
### Initializing Session Paths
1. `SessionManager.initialize_session_paths` is called, which instantiates `DirectoryManager` to get the system logs directory.
2. It checks for `last_session.id` in the logs directory.
3. If the file exists, it checks if the modification time is less than 300 seconds (5 minutes).
4. If within the time limit, the existing ID is used as `session_timestamp` (warm session).
5. If no warm session is found, a new `session_timestamp` is generated using `datetime.now().strftime("%Y%m%d_%H%M%S")`, and this new ID is written to `last_session.id`.
6. The function then constructs specific file paths for chat history and thinking logs within the appropriate subdirectories.
7. Finally, it updates several global attributes on `func` (`ACTIVE_ERROR_FILENAME`, `SESSION_ERROR_FILENAME`, etc.) using the determined `session_timestamp`.

## Changing it
### Adjusting Session Warm Timeout
1. Modify the comparison `(time.time() - file_mod_time) < 300` within `SessionManager.initialize_session_paths` to change the 5-minute persistence window.
2. Ensure that `func.log` is used appropriately if the timeout logic needs to report changes.

### Modifying Log Path Structure
1. Change the subdirectory names used in `os.path.join` when constructing `chat_log_folder` or `think_logs_base_dir` inside `SessionManager.initialize_session_paths`.
2. Verify that `DirectoryManager().get_system_logs_directory()` returns the expected base path.

## Contracts & pitfalls
- The session persistence relies on the modification time (`os.path.getmtime`) of `last_session.id` being accurate.
- The logic assumes that `func.read_file` and `func.write_to_file` handle file I/O errors gracefully, as the code does not implement explicit try/except blocks around these calls.
- The creation of `func.SESSION_ERROR_FILENAME` relies on the `logs` subdirectory existing, which is ensured by `os.makedirs(os.path.dirname(func.SESSION_LOG_FILENAME), exist_ok=True)`.
- The workspace path generation is currently commented out and relies on configuration settings not fully implemented in this file.

## Configuration
No configuration.
