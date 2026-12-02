## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| WindowsTaskBackend | /src/ai/system_service/windows_task.py |

This component is responsible for managing the deployment and lifecycle of the AI service using the Windows Task Scheduler. It encapsulates the logic necessary to define, install, start, stop, and query the status of a scheduled task named "JARVIS". It specifically targets running the service under the current user's context, which allows the service to access the user's local AI configuration and model cache without requiring elevated administrator privileges for standard operation.

This class acts as a concrete implementation of the `ServiceBackend` interface for the Windows operating system. It relies on `ai/system_service/runner.py` to determine the necessary root directories and log paths, and it utilizes `ai/system_service/launcher.py` to construct the command arguments for the task execution. It provides the necessary abstraction layer for the application to manage platform-specific service deployment.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `current_user()` | Function | Determines the current user's full identity string from environment variables or the user's home directory. |
| `WindowsTaskBackend` | Class | Implements the service backend logic for Windows Task Scheduler. |
| `WindowsTaskBackend.available()` | Method | Checks if the `schtasks` command is available on the system. |
| `WindowsTaskBackend.render(launch: Launch, boot: bool = False)` | Method | Generates the XML definition required for the Windows Task Scheduler based on the provided launch configuration and boot trigger preference. |
| `WindowsTaskBackend.install(launch: Launch, boot: bool = False)` | Method | Creates the scheduled task using `schtasks` after generating the XML definition. |
| `WindowsTaskBackend.uninstall()` | Method | Deletes the scheduled task. |
| `WindowsTaskBackend.start()` | Method | Triggers the execution of the scheduled task. |
| `WindowsTaskBackend.stop()` | Method | Stops the running scheduled task. |
| `WindowsTaskBackend.restart()` | Method | Stops the task, waits briefly, and then starts it again. |
| `WindowsTaskBackend.enable()` | Method | Enables the scheduled task and starts it. |
| `WindowsTaskBackend.disable()` | Method | Disables the scheduled task. |
| `WindowsTaskBackend.status()` | Method | Queries the Task Scheduler and PowerShell to retrieve the current operational status of the task. |
| `WindowsTaskBackend.logs(lines: int = 100, follow: bool = False)` | Method | Reads and prints the latest log entries from the service log file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `render` method constructs a complex XML structure conforming to the Windows Task Scheduler schema, dynamically setting triggers (Logon vs. Boot) and principal details based on input flags. The `status` method executes a PowerShell script via `subprocess` to query task metadata and then cross-references this with state data read from the service runner's state file.
- **Side Effects:** The code extensively interacts with the operating system via `subprocess` calls to `schtasks` and `powershell`. It reads and writes to the filesystem when creating/deleting temporary XML files during installation, and when reading/writing the service log file via `self.log_path`.
- **Error Handling:** The `install` method specifically catches `ServiceError` during task creation and raises a more specific `ServiceError` if the `boot` flag is set but the task creation fails, indicating the need for elevation. The `status` method includes robust error handling for when PowerShell is unavailable, falling back to checking task existence via `schtasks`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `USERNAME` — Provides the current user's name. If unset, the system defaults to the user's home directory name.
- `USERDOMAIN` — Provides the domain name associated with the current user.

**Module Dependencies:**
- **Standard/External:** `os`, `subprocess`, `tempfile`, `time`, `pathlib`, `typing`, `xml.sax.saxutils`.
- **Internal:** [ai/system_service/runner.md] (as `service_runner`), [ai/system_service/base.md] (as `ServiceBackend`, `ServiceError`, `ServiceStatus`), [ai/system_service/launcher.md] (as `Launch`).
