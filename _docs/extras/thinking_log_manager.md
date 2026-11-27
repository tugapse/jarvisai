## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ThinkingLogManager** | [extras/thinking_log_manager.py](/extras/thinking_log_manager.py) |

This component is responsible for managing persistent logs related to the AI's internal "thinking" processes. It provides mechanisms to safely write, read, and structure these logs, ensuring that concurrent access from multiple threads or processes does not result in data corruption.

It functions as a specialized logging service within the application architecture. It relies on [DirectoryManager](/ai/services/directory_manager.md) to determine system log locations and uses file locking primitives to guarantee atomic write operations across both a specific log file and a designated active session log.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ThinkingLogManager` | Class | Manages log file creation, writing, and reading for thinking processes. |
| `write_thinking_log` | Method | Appends the provided string content to both the specific log file and the active session log. |
| `write_session_header` | Method | Writes a session start header, including a timestamp and optional tags, to both log files. |
| `read_thinking_log` | Method | Reads and returns the entire content of the specific thinking log file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes paths based on configuration and system directories. Writing operations are guarded by an exclusive file lock acquired via `os.open` with `os.O_EXCL`. This lock is held while writing to both the designated log file and the active session log.
- **Side Effects:** Reads and writes to the filesystem (creating directories, opening/writing/deleting lock files).
- **Error Handling:** `_acquire_write_lock` raises `TimeoutError` if the lock cannot be acquired within `max_lock_wait_time` or `IOError` for other file system issues. `write_thinking_log` catches these errors and prints a message; `write_session_header` silently ignores them. `read_thinking_log` returns an empty string upon `IOError`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `errno`, `datetime`
- **Internal:** [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md)