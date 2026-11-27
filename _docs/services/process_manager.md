## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ProcessManager | [services/process_manager.py](/services/process_manager.py) |

This component provides a robust mechanism for managing and tracking the state of multiple running instances of the JARVIS application. It achieves this by creating and managing PID files, which act as persistent registry entries. Each running instance locks its designated PID file to ensure exclusive control over its state, which is serialized into a standardized `key: value` format within that file.

The `ProcessManager` acts as a core service layer component within the application architecture. It allows other parts of the system to query the status of all active instances by scanning the PID directory, and it provides methods for an instance to register itself, update its status, and gracefully shut down, ensuring consistency across distributed or multi-threaded deployments.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ProcessManager.is_process_running(pid)` | Static Method | Checks if a process with the given PID is currently running, using OS-specific methods. |
| `ProcessManager.get_current_process_id()` | Static Method | Retrieves the Process ID of the current running process. |
| `ProcessManager.serialize(state)` | Static Method | Renders a state dictionary into a standardized, aligned string format suitable for PID file storage. |
| `ProcessManager.parse(text)` | Static Method | Parses a string containing serialized state lines back into a dictionary. |
| `ProcessManager.set_state(key, value)` | Static Method | Sets a specific status field for the current instance and triggers a save if the instance holds the lock. |
| `ProcessManager.list_instances(pid_directory)` | Static Method | Scans a directory for PID files, checks process liveness, and returns the status of all live instances. |
| `ProcessManager.__init__(directory_manager)` | Constructor | Initializes a new `ProcessManager` instance, linking it to a `DirectoryManager`. |
| `ProcessManager.write(content)` | Method | Writes the serialized state content to the associated PID file handle atomically. |
| `ProcessManager.start()` | Method | Registers the current process by acquiring an exclusive lock on its PID file and writing initial status information. |
| `ProcessManager.shutdown()` | Method | Gracefully cleans up the instance by removing the PID file and releasing the lock. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system relies on file locking (`fcntl` on Unix, custom Windows process checking) to manage state integrity. State updates are managed via `_state` dictionary, which is serialized using fixed-width alignment based on `ProcessManager.FIELDS`. Instance registration involves acquiring an exclusive lock and writing the initial state, while listing involves non-exclusive locking and process liveness checks (`os.kill` or `_windows_process_running`).
- **Side Effects:** Reads and writes to the filesystem (PID files), uses OS-level process control (`os.kill`, `os.remove`), and utilizes platform-specific system calls (`fcntl`, `ctypes` on Windows).
- **Error Handling:** Catches `ProcessLookupError` and `PermissionError` during process checks. `start()` raises `RuntimeError` if the PID file is already locked. `set_state` raises `ValueError` for unknown fields. `list_instances` handles `FileNotFoundError` and `OSError` during file reading.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `datetime`, `pathlib`, `typing`, `fcntl` (optional).
- **Internal:** [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.functions.func](/ai/functions.md).