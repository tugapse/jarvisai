## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ServiceBackend | /ai/system_service/base.py |

This component defines the abstract interface, `ServiceBackend`, which dictates how any platform-specific service management logic (like systemd or Task Scheduler) must behave. It establishes a contract for managing the Brain Server lifecycle, including installation, starting, stopping, and checking the status of the service on a given operating system.

This file serves as the core abstraction layer within the service management architecture. Concrete implementations of `ServiceBackend` are responsible for translating the generic service operations into platform-specific commands, utilizing helper classes like [Launch](/ai/system_service/launcher.md) to define service configurations. It relies on the `Runner` type alias to execute external shell commands.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ServiceError` | Class | Exception raised when a service operation fails, intended for user-facing error reporting. |
| `ServiceStatus` | Class | Data structure holding the current operational state of a service (installed, active, PID, etc.). |
| `Runner` | Type | A callable type alias representing a function that executes a subprocess and returns a `subprocess.CompletedProcess`. |
| `ServiceBackend` | Class | Abstract base class defining the required methods for platform-specific service management. |
| `ServiceBackend.run()` | Method | Executes a platform command using the configured runner, raising `ServiceError` if the command fails or the executable is missing. |
| `ServiceBackend.available()` | Method | Abstract method returning a string indicating why the backend is not applicable, or `None` if it is applicable. |
| `ServiceBackend.render()` | Method | Abstract method that generates the service definition file (e.g., unit file) without installing it. |
| `ServiceBackend.install()` | Method | Abstract method that writes and registers the service definition and enables autostart, returning the installation path. |
| `ServiceBackend.uninstall()` | Method | Abstract method to stop the service and remove its definition from the system. |
| `ServiceBackend.start()` | Method | Abstract method to initiate the service process. |
| `ServiceBackend.stop()` | Method | Abstract method to terminate the running service process. |
| `ServiceBackend.enable()` | Method | Abstract method to configure the service to start automatically on boot and start it immediately. |
| `ServiceBackend.disable()` | Method | Abstract method to prevent automatic startup on boot and stop the service immediately. |
| `ServiceBackend.status()` | Method | Abstract method returning the current state of the service encapsulated in a `ServiceStatus` object. |
| `ServiceBackend.logs()` | Method | Abstract method to retrieve the last N log lines, optionally following the output stream, returning an exit code. |
| `ServiceBackend.notes()` | Method | Method returning a list of supplementary information the user should know after installation. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` method encapsulates command execution via the injected `_runner`. It handles `FileNotFoundError` for missing executables and checks the return code of the subprocess to raise a descriptive `ServiceError` if the command fails. The `restart` method provides a convenience wrapper by calling `stop()` followed by `start()`.
- **Side Effects:** The `run` method interacts with the operating system by executing external commands via `subprocess`. The abstract methods (`install`, `uninstall`, `start`, `stop`, `enable`, `disable`, `logs`) are expected to perform system-level I/O and process control.
- **Error Handling:** `ServiceError` is explicitly raised in `run` if the command execution fails or if the return code is non-zero and `check` is true.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `subprocess`, `abc`, `dataclasses`, `typing`
- **Internal:** [ai/system_service/launcher.md]
