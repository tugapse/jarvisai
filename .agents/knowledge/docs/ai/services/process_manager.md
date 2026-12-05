# ProcessManager (`src/ai/services/process_manager.py`)

This file manages the lifecycle and state persistence of running JARVIS instances by using PID files and file locking mechanisms across different operating systems.

## Look here to
- check if a specific PID is currently active using `ProcessManager.is_process_running`
- implement the startup sequence for a new instance using `ProcessManager.start`
- understand how to read the status of all running instances from a directory using `ProcessManager.list_instances`
- modify how state values are truncated before being saved to the PID file
- determine the required fields for a process state entry (`ProcessManager.FIELDS`)

## Not here
- The implementation details of file system operations like directory creation are handled by `DirectoryManager` ([ai/services/directory_manager.md]).
- The general utility functions like error logging are imported from `ai.functions` ([ai/functions.md]).
- The overall structure of the AI package is defined in `ai/__init__.py` ([ai/__init__.md]).

## How it works
### Listing Instances
1. `ProcessManager.list_instances(pid_directory)` iterates over files in `pid_directory`.
2. For each file ending in `.pid`, it attempts to acquire a shared lock using `_try_lock(handle, exclusive=False)`.
3. If the lock is acquired, it checks if the process is running using `ProcessManager.is_process_running(pid)`.
4. If the process is not running, the file is removed (`os.remove(path)`).
5. If the process is running, the content is parsed using `ProcessManager.parse(handle.read())` and added to the list.

### Starting a New Instance
1. An instance initializes, setting its PID and obtaining a `DirectoryManager` dependency.
2. `instance.start()` constructs the full PID file path within the directory provided by `directory_manager.get_pid_directory()`.
3. It attempts to acquire an exclusive lock using `_try_lock(self.lock_handle, exclusive=True)`. If this fails, a `RuntimeError` is raised.
4. The instance state is updated with PID, install path, and start time.
5. The state is serialized using `ProcessManager.serialize` and written atomically to the PID file using `instance.write()`.

### Saving State
1. `ProcessManager.set_state(key, value)` updates the internal `ProcessManager._state` dictionary after cleaning the value.
2. If the instance is registered (`ProcessManager._instance is not None`) and holds a lock, it calls `ProcessManager.save()`.
3. `ProcessManager.save()` delegates the writing to the registered instance's `write()` method, which ensures the content is flushed and synced to disk.

## Changing it
### Modifying the PID File Format
1. Update `ProcessManager.FIELDS` with the new field names.
2. Update `ProcessManager.MAX_VALUE_LENGTH` if the new field requires more space.
3. Update `ProcessManager.serialize` to correctly handle the new field order.
4. Update `ProcessManager.parse` if the new field requires different parsing logic (though current logic handles most).

### Changing Lock Acquisition Logic
1. Modify `_try_lock` to change the locking behavior (e.g., changing `LOCK_NB` or the exclusive flag).
2. If changing the behavior, test how `ProcessManager.list_instances` handles the new lock acquisition result.

## Contracts & pitfalls
- The PID file format relies strictly on the order defined in `ProcessManager.FIELDS` for serialization.
- `ProcessManager.set_state` relies on the instance having successfully called `start()` to hold a lock; otherwise, state changes are not persisted.
- `ProcessManager.list_instances` assumes that if a file exists but the process is gone, the lock can be taken to confirm staleness and remove the file.
- `_windows_process_running` returns `True` on `ERROR_ACCESS_DENIED` (Error 5), meaning the process exists but the current user cannot query it; this is treated as "running."

## Configuration
No configuration.
