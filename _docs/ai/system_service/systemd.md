## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SystemdUserBackend | /ai/system_service/systemd.py |

This component provides the backend implementation for managing a service using `systemd` user units on Linux systems. Its primary responsibility is to abstract the complex interactions with `systemctl` and `loginctl`, allowing the service management layer to install, start, stop, and query the status of a service defined as `jarvis.service`.

This class acts as a concrete implementation of the `ServiceBackend` interface, fitting into the service management layer of the application. It relies on configuration details provided by [ai/system_service/launcher.md] and utilizes definitions from [ai/system_service/base.md] to handle service lifecycle events.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SystemdUserBackend` | Class | Manages the lifecycle of a systemd user service. |
| `unit_dir` | Function | Determines the correct configuration directory for the systemd user unit file. |
| `quote` | Function | Escapes a string to be safely used as a single word in a systemd unit file. |
| `quote_env` | Function | Formats a key-value pair for use in the `Environment=` directive of a systemd unit file. |
| `parse_show` | Function | Parses environment variable output from `systemctl show-environment` into a dictionary. |
| `unit_path` | Property | Returns the absolute `Path` object pointing to the generated `jarvis.service` unit file. |
| `systemctl` | Method | Executes a command against the systemd user manager (e.g., `systemctl --user ...`). |
| `available` | Method | Checks if the systemd user manager is accessible on the current system. |
| `render` | Method | Generates the complete content string for the `jarvis.service` unit file based on launch parameters. |
| `install` | Method | Creates the necessary directory structure, writes the unit file, and enables the service. |
| `uninstall` | Method | Disables and removes the service unit file. |
| `start` | Method | Instructs systemd to start the service. |
| `stop` | Method | Instructs systemd to stop the service. |
| `restart` | Method | Instructs systemd to restart the service. |
| `enable` | Method | Enables the service to start automatically on boot. |
| `disable` | Method | Disables the service from starting automatically. |
| `linger` | Method | Checks if the user session is configured to linger across logins. |
| `status` | Method | Queries systemd for the current operational state of the service and returns a `ServiceStatus` object. |
| `logs` | Method | Executes `journalctl` to retrieve logs for the service. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `render` method constructs the service file content by merging the launch environment with runtime environment variables. The `status` method queries multiple systemd properties (`LoadState`, `ActiveState`, etc.) and aggregates them into a structured `ServiceStatus`.
- **Side Effects:** The code heavily interacts with the operating system via `subprocess` calls to `systemctl` and `loginctl`. It reads and writes to the filesystem by creating and modifying the unit file located in `~/.config/systemd/user/`.
- **Error Handling:** Catches `ServiceError` when checking systemd availability. The `logs` method specifically handles `FileNotFoundError` for `journalctl` and `KeyboardInterrupt`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `XDG_CONFIG_HOME` — Specifies the base directory for user configuration files; defaults to `~/.config`.

**Module Dependencies:**
- **Standard/External:** `subprocess`, `pathlib`, `os`, `getpass`, `typing`.
- **Internal:** [ai/system_service/base.md] (as `ServiceBackend`, `ServiceError`, `ServiceStatus`), [ai/system_service/launcher.md] (as `Launch`, `RUNTIME_ENV`).
