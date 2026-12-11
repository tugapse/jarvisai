# ThinkingLogManager (`src/ai/extras/thinking_log_manager.py`)

This class manages the creation, writing, and reading of AI's internal thought process logs, ensuring thread-safe access via file locking.

## Look here to
- How do I change the default log directory structure for thinking logs?
- Where is the logic to ensure the log file name ends with ".log"?
- How can I modify the timeout or polling interval for acquiring the write lock?
- How is the active session log path determined, especially if `DirectoryManager` returns None?
- What happens when `write_thinking_log` fails to acquire a lock?

## Not here
- The definition of `ProgramConfig` or `ProgramSetting` is in [ai/config.md](/ai/config.md).
- The core directory resolution logic is handled by [ai/services/directory_manager.py](/ai/services/directory_manager.md).
- The general structure of the AI application is defined in [ai/__init__.py](/ai/__init__.md).

## How it works
### Initialization Flow
1. The `ThinkingLogManager` is initialized, setting `max_lock_wait_time` and `lock_poll_interval`.
2. The `log_file_name` is sanitized (spaces replaced with underscores, ensures `.log` suffix).
3. `DirectoryManager` is used to get the system logs directory, and the specific log directory (`self.log_dir`) is created if it doesn't exist.
4. The specific log path (`self.log_file_path`) and the lock file path (`self.lock_file_path`) are constructed.
5. The active base log directory is determined, and `self._default_log_filename` is set to point to `active_thinking_process.log` within that base.

### Writing Content Flow (`write_thinking_log`)
1. `_acquire_write_lock` is called to gain exclusive access to `self.lock_file_path`.
2. If successful, content is appended to `self.log_file_path`.
3. Content is also appended to `self._default_log_filename`.
4. `_release_write_lock` is called in the `finally` block to remove the lock file.
5. If locking or writing fails, an error message is printed, and the lock is still released.

### Writing Session Header Flow (`write_session_header`)
1. `_acquire_write_lock` is called.
2. A timestamped header string is generated.
3. The header is appended to `self.log_file_path`.
4. The header **overwrites** (`"w"`) `self._default_log_filename`.
5. `_release_write_lock` is called in the `finally` block.

### Reading Log Flow (`read_thinking_log`)
1. Checks if `self.log_file_path` exists. If not, returns `""`.
2. If it exists, the file is opened in read mode (`"r"`) and its entire content is returned.
3. If an `IOError` occurs during reading, an empty string is returned.

## Changing it
### Altering Log File Naming Conventions
1. Modify `DEFAULT_FILENAME` or the logic within `__init__` to change the default name.
2. If changing the logic, ensure the sanitization step (`str(actual_name).replace(" ", "_")`) is updated to match the new naming rules.
3. Verify that any calling code expects the `.log` suffix to be present.

### Changing Lock Behavior
1. Adjust `max_lock_wait_time` or `lock_poll_interval` in the `__init__` signature or default values.
2. If changing the timeout logic, review `_acquire_write_lock` to ensure the `TimeoutError` is raised correctly based on the new time constraints.

## Contracts & pitfalls
- The lock acquisition relies on `os.open(..., os.O_EXCL)` succeeding; if it fails with `errno.EEXIST`, it enters a polling loop.
- `write_session_header` **overwrites** (`"w"`) `self._default_log_filename`, meaning only the last session header written will persist in that file.
- `write_thinking_log` writes to both the specific log file and the active session log, which must be accounted for by consumers.
- `read_thinking_log` returns `""` upon any `IOError` or if the file is missing, which is the expected fallback behavior.

## Configuration
No configuration.
