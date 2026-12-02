## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionManager | /ai/services/session_manager.py |

This component is responsible for managing the lifecycle and identification of application sessions. Its primary function is to generate unique, time-stamped identifiers for sessions and to ensure that the necessary directory structures for logging and data storage exist. Crucially, it implements a persistence mechanism to detect and resume a "warm" session if the previous session file was modified within the last five minutes.

The `SessionManager` acts as a core service layer component within the application architecture. It relies on the `DirectoryManager` in [ai/services/directory_manager.md] to locate system log directories and utilizes functions from [ai/functions.md] for file I/O operations. It interfaces with the application's configuration via [ai/config.md] to determine pathing conventions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| SessionManager.initialize_session_paths | Static Method | Generates and ensures existence of session-specific directories and file paths. Attempts to resume the most recent session if it's 'warm'. Takes `ProgramConfig` as input and returns a dictionary of session paths. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The method first checks for a `last_session.id` file in the system logs directory. If found, it checks the file's modification time against a 300-second threshold to determine if the session is "warm." If warm, the existing ID is reused; otherwise, a new timestamped ID is generated and written to the pointer file. It then constructs specific file paths for chat history and LLM thinking logs based on this ID, ensuring the parent directories exist before assignment.
- **Side Effects:** Reads from and writes to the filesystem (specifically `last_session.id`, chat history JSON, and thinking log files). It also calls `func.log` and `func.debug` which imply logging side effects.
- **Error Handling:** The code checks for the existence of directories before attempting to create files within them, using `os.makedirs(..., exist_ok=True)` to prevent errors during directory creation. It logs a warning if the chat log path is not configured.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `datetime`, `typing`
- **Internal:** [ai/functions.md], [ai/config.md], [ai/services/directory_manager.md]
