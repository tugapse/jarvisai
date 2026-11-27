## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SessionManager | [services/session_manager.py](/services/session_manager.py) |

This component is responsible for managing the lifecycle and persistence of application sessions. Its primary duty is to generate unique, time-stamped identifiers for sessions and to ensure that necessary directory structures for logging and data storage exist before session operations begin. A key feature is the ability to detect and resume a "warm" session if the previous session ID file was modified within the last five minutes.

As a service layer component, `SessionManager` acts as a gatekeeper for session state, interfacing with lower-level utilities like [DirectoryManager](/ai/services/directory_manager.md) to handle file system operations. It coordinates the creation of session-specific paths for chat history and thinking logs, ensuring that subsequent operations within the application context, such as those managed by [ai.functions](/ai/functions.md), operate within the correct, isolated session boundaries.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| SessionManager.initialize_session_paths | Static Method | Generates and ensures existence of session-specific directories and file paths. It attempts to resume the most recent session if it's 'warm' (modified within 5 minutes). Args: config (ProgramConfig). Returns: A dictionary containing the generated session paths and identifiers. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The method first checks for a persistence file (`last_session.id`). If it exists, it checks the file's modification time against the current time to determine if the session is "warm" (less than 300 seconds old). If warm, the existing ID is reused; otherwise, a new timestamped ID is generated and written to the persistence file. It then constructs specific file paths for chat logs and thinking logs based on this session ID.
- **Side Effects:** Reads from and writes to the filesystem (e.g., `os.path.exists`, `os.path.getmtime`, `func.read_file`, `func.write_to_file`, `os.makedirs`). It also calls methods on `DirectoryManager` to interact with the system's log directories.
- **Error Handling:** The code includes a warning mechanism if the chat log path is not configured, logging a warning via `func.log`. Directory creation uses `exist_ok=True` to prevent errors if directories already exist.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `datetime`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md).