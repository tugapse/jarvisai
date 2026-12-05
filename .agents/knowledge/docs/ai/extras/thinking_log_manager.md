# ThinkingLogManager (`src/ai/extras/thinking_log_manager.py`)

This class manages the creation, writing, and reading of AI's internal thought process logs, ensuring thread-safe access via file locking.

## Look here to
- How to change the default location or naming convention for thinking logs?
- What controls the timeout and polling interval when acquiring a file lock?
- How to ensure content is written to both the specific log file and the active session log?
- Where is the logic for creating the necessary log directories located?

## Not here
- The definition of system log directories: handled by [ai/services/directory_manager.py](/ai/services/directory_manager.md).
- The structure of configuration settings: defined in [ai/config.py](/ai/config.md).
- The general package initialization: handled by [ai/__init__.py](/ai/__init__.md).

## How it works
### Initializing the Manager
1. The `ThinkingLogManager` is initialized, setting `max_lock_wait_time` and `lock_poll_interval`.
2. The `log_file_name` is sanitized (spaces replaced with underscores, ensures `.log` extension).
3. `DirectoryManager` is used to get the system logs directory, and the specific log directory (`self.log_dir`) is created if it does not exist.
4. The specific log file path (`self.log_file_path`) and the lock file path (`self.lock_file_path`) are determined.
5. The active session log path (`self._default_log_filename`) is determined based on the system logs directory or the local log directory.

### Writing Thinking Log Content
1. `_acquire_write_lock` is called, which loops, attempting to create an exclusive lock file (`os.O_CREAT | os.O_EXCL`).
2. If the lock cannot be acquired due to `errno.EEXIST`, it waits for `lock_poll_interval` up to `max_lock_wait_time`. If the time expires, it raises `TimeoutError`.
3. Once the lock is acquired, the `content` is appended to both `self.log_file_path` and `self._default_log_filename`.
4. `_release_write_lock` is called in the `finally` block to remove the lock file.

### Writing Session Header
1. `_acquire_write_lock` is called.
2. A timestamped header string is generated.
3. The header is appended to `self.log_file_path`.
4. The header *overwrites* (`"w"`) `self._default_log_filename`.
5. `_release_write_lock` is called in the `finally` block.

### Reading Thinking Log
1. The code checks if `self.log_file_path` exists. If not, it returns `""`.
2. If it exists, the entire content of `self.log_file_path` is read and returned.

## Changing it
### Changing Log File Naming and Location
1. Modify `DEFAULT_LOG_SUBDIR` or `DEFAULT_FILENAME` constants.
2. If changing behavior based on `log_file_name` being `None`, review the logic in `__init__` where `actual_name` is determined.
3. If changing how the base log directory is derived, modify the call to `DirectoryManager().get_system_logs_directory()` in `__init__`.

### Modifying Lock Behavior
1. Adjust `max_lock_wait_time` or `lock_poll_interval` in the `__init__` signature or default values.
2. If the locking mechanism needs to change (e.g., from file system locks to advisory locks), modify `_acquire_write_lock` and `_release_write_lock`.

## Contracts & pitfalls
- `write_session_header` overwrites the active session log (`self._default_log_filename`), while `write_thinking_log` appends to it.
- The lock acquisition relies on `os.O_EXCL` on the lock file; failure to handle `errno.EEXIST` correctly breaks thread safety.
- `read_thinking_log` returns `""` on any `IOError` or if the file is missing, which is the defined fallback behavior.
- The active session log path (`self._default_log_filename`) is determined by checking `base_log_dir` from `DirectoryManager()`, which might be `None`.

## Configuration
No configuration.
