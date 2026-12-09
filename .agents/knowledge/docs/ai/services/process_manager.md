# ProcessManager (`src/ai/services/process_manager.py`)

This file manages the lifecycle and state persistence of running JARVIS instances by creating and reading PID files that contain process metadata.

## Look here to
- How do I check if a specific PID is still active across different OSes?
- Where is the logic to list all currently running JARVIS instances from a directory?
- How do I ensure my process state is saved atomically when I change a field?
- What are the exact fields that must be present in the PID file state?
- How do I start a new instance and acquire the exclusive lock on its PID file?

## Not here
- The specific implementation of file system operations like creating directories: handled by [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The definition of the core functions used for logging/error handling: found in [ai/functions.md](/ai/functions.md).
- The overall structure of the AI package: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Listing Instances
1. `ProcessManager.list_instances(pid_directory)` iterates through files in `pid_directory`.
2. For each potential PID file, it attempts a non-exclusive lock using `_try_lock(handle, exclusive=False)`.
3. If the lock is acquired, it checks process liveness using `ProcessManager.is_process_running(pid)`.
4. If the process is not running (`stale` is True), the file is removed via `os.remove(path)`.
5. If the process is running, `ProcessManager.parse(handle.read())` reads the state.
6. The resulting state dictionary is added to the list, and the final list is sorted by PID.

### Starting a New Instance
1. An instance is initialized, setting its PID and obtaining a reference to the `DirectoryManager`.
2. `ProcessManager.start()` constructs the full PID file path using `self.directory_manager.get_pid_directory()`.
3. It opens the file for read/write (`"w+"`) and attempts to acquire an exclusive lock using `_try_lock(self.lock_handle, exclusive=True)`.
4. If the lock fails, a `RuntimeError` is raised, indicating the process is already running.
5. The instance updates the global `ProcessManager._state` with PID and timestamp information.
6. `self.write()` is called to serialize and write the initial state to the PID file.

### Saving State
1. `ProcessManager.set_state(key, value)` updates the internal `ProcessManager._state` dictionary after cleaning the value.
2. If the instance holds a lock (`ProcessManager._instance` is set and `lock_handle` is active), `ProcessManager.save()` is called.
3. `ProcessManager.save()` delegates the writing to the active instance's `write()` method, which ensures atomic update via file seeking, truncation, and `os.fsync()`.

## Changing it
### Modifying the State Fields
1. Update `ProcessManager.FIELDS` to include the new field name.
2. Update the serialization logic in `ProcessManager.serialize` to handle the new field.
3. Update the validation logic in `ProcessManager.set_state` to accept the new field name.
4. Update any calling code that initializes state to provide a value for the new field.

### Changing PID File Location
1. Modify the logic within `ProcessManager.__init__` or `ProcessManager.start` to use a different path derived from `DirectoryManager`.
2. Ensure that `self.pid_file` is correctly constructed using the new path structure.

## Contracts & pitfalls
- The PID file format relies strictly on `key: value` lines, where values are bounded by `MAX_VALUE_LENGTH` (200 chars).
- When listing instances, if a file is locked but the process is dead, it is removed; if it is unlocked but the process is alive, it is kept.
- On Windows, `_windows_process_running` returns `True` if `GetExitCodeProcess` fails to return `STILL_ACTIVE`, which is treated as a live instance.
- `ProcessManager.set_state` only saves if the current instance holds the lock; changes made by a non-locking process will not persist.
- `shutdown()` behavior differs significantly between Unix (removes file first) and Windows (closes handle first) regarding visibility to listing processes.

## Configuration
No configuration.
