## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ProcessManager | /ai/services/process_manager.py |

This component is responsible for managing the lifecycle and state registration of running Jarvis instances. It achieves this by creating and maintaining exclusive lock files (PID files) in a designated directory. By holding an exclusive lock on its PID file, an instance signals its active presence, allowing other components to query the system state.

The `ProcessManager` acts as a central service layer for process discovery and state persistence. It interacts with the filesystem via [DirectoryManager](/ai/services/directory_manager.md) to manage PID directories. It uses its internal state, which is serialized and saved to the PID file, to provide a snapshot of the running agent's configuration and activity, which other components can read via [ProcessManager.list_instances](/ai/services/process_manager.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ProcessManager.is_process_running` | Static Method | Checks if a process with the given PID is currently running, handling OS-specific checks. |
| `ProcessManager.get_current_process_id` | Static Method | Retrieves the Process ID of the current running process. |
| `ProcessManager.serialize` | Static Method | Renders a state dictionary into a standardized, aligned string format suitable for PID files. |
| `ProcessManager.parse` | Static Method | Parses a string from a PID file back into a state dictionary. |
| `ProcessManager.set_state` | Static Method | Sets a specific status field for the current process and triggers a save if the instance is active. |
| `ProcessManager.list_instances` | Static Method | Scans the PID directory, checks locks, and returns a list of state dictionaries for all live instances. |
| `ProcessManager.__init__` | Constructor | Initializes a new `ProcessManager` instance, requiring a `DirectoryManager` dependency. |
| `ProcessManager.write` | Method | Writes the current serialized state content to the active PID file handle atomically. |
| `ProcessManager.start` | Method | Registers the instance by acquiring an exclusive lock on its PID file and writing initial status information. |
| `ProcessManager.shutdown` | Method | Gracefully terminates the instance by removing the PID file and releasing the lock. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The core logic revolves around file locking (`fcntl` on Unix, custom Windows checks) to ensure only one instance can modify its state at a time. State management involves serialization (formatting key: value pairs) and parsing, allowing for robust state persistence across restarts. The `list_instances` method actively cleans up stale PID files by attempting to acquire a shared lock and verifying process liveness via `is_process_running`.
- **Side Effects:** Reads and writes to the filesystem (creating, reading, removing PID files in the directory managed by `DirectoryManager`). It interacts with the operating system kernel to check process liveness (`os.kill`, `ctypes` on Windows).
- **Error Handling:** Catches `ProcessLookupError` and `PermissionError` during process checks. `set_state` raises a `ValueError` if an unknown field is provided. `start` raises a `RuntimeError` if the PID file is already locked.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `datetime`, `pathlib`, `typing`, `fcntl` (optional/platform-specific), `ctypes` (Windows-specific).
- **Internal:** [DirectoryManager](/ai/services/directory_manager.md), [ai.functions](/ai/functions.md).
