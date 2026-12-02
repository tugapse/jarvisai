## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ThinkingLogManager | /ai/extras/thinking_log_manager.py |

This component is responsible for managing persistent logs related to the AI's internal "thinking" processes. Its primary function is to provide robust, thread-safe mechanisms for writing, reading, and structuring these thought logs, ensuring that log entries are correctly captured and persisted across sessions.

It serves as a specialized logging service within the application architecture. It relies on [ai/services/directory_manager.md] to determine the correct system log directories, and it interacts with configuration settings defined in [ai/config.md] to manage its operational parameters.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ThinkingLogManager` | Class | Manages the creation, writing, and reading of logs related to the AI's internal thought processes. |
| `write_thinking_log` | Method | Writes the provided string content to both the specific log file and the active session log. |
| `write_session_header` | Method | Writes a session start header to both the specific log file and the active session log. |
| `read_thinking_log` | Method | Reads and returns the entire content of the specific thinking log file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes by determining a specific log file path within the system's log directory, falling back to defaults if necessary. It uses a file locking mechanism (`_acquire_write_lock`) based on `os.open` with `O_EXCL` to ensure exclusive write access. Writing operations append content to both the designated log file and a globally active session log file.
- **Side Effects:** The code interacts with the filesystem by creating directories (`os.makedirs`), opening, writing to, and removing lock files (`os.open`, `os.remove`). It also reads from the filesystem (`os.path.exists`, `open`).
- **Error Handling:** The `_acquire_write_lock` method explicitly handles `errno.EEXIST` by polling up to `max_lock_wait_time`, raising a `TimeoutError` upon failure. Write methods catch `TimeoutError` and `IOError`, printing an error message to standard output upon failure to write.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `errno`, `datetime`
- **Internal:** [ai/config.md] (as `ProgramConfig`, `ProgramSetting`), [ai/services/directory_manager.md] (as `DirectoryManager`)
