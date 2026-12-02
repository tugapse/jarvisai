## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **service** | [ai/cli/service.py](/ai/cli/service.py) |

This component provides the command-line interface for managing the Brain Server as a persistent background service on the host operating system. Its primary responsibility is to handle the lifecycle management of the server, including installation, starting, stopping, enabling/disabling autostart, and viewing logs, abstracting OS-specific service mechanisms like systemd or Task Scheduler.

This module acts as a primary controller within the application's service layer. It interfaces with the underlying service management logic found in [ai/system_service/launcher.md] and [ai/system_service/runner.md] to execute commands. It relies on [ai/cli/base.md] for core CLI structure and [ai/functions.md] for output formatting, fitting into the application's operational infrastructure layer.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the service commands with the main CLI subparsers. |
| `add_legacy` | Function | Placeholder for adding legacy service commands. |
| `server_endpoint` | Function | Calculates the network URL and port where the Brain Server is accessible based on `config.json`. |
| `probe` | Function | Attempts to connect to the server's `/api/health` endpoint to check if the server is responding. |
| `describe_health` | Function | Converts the health response dictionary from `probe` into a human-readable status string. |
| `server_engine_missing` | Function | Checks if the necessary Python libraries (`fastapi`, `uvicorn`) required to run the server engine are installed. |
| `service_command` | Function | The main handler function that processes the requested service action (`install`, `status`, `start`, etc.). |
| `_install` | Function | Handles the specific logic for installing or reinstalling the service definition. |
| `_print_status` | Function | Formats and prints the current status of the managed service, including health checks. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `service_command` function acts as a dispatcher, determining the required action from command-line arguments. It uses `get_backend` to determine the OS-specific service manager. For actions like `install`, it calls `backend.install` after checking for necessary prerequisites (like installed server engines). Status checks involve calling `server_endpoint` to find the URL and then `probe` to check the server's health.
- **Side Effects:** Interacts with the filesystem by reading `config.json` (in `server_endpoint`) and by interacting with the OS service manager (via `backend.install`, `backend.start`, `backend.stop`, etc.). It may also write to environment files managed by the runner.
- **Error Handling:** Catches `ServiceError` from the service backend to report management failures to the user. It also handles `OSError`, `ValueError`, and `TypeError` during configuration file reading.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `sys`, `urllib.request`
- **Internal:** [ai/cli/base.md], [ai/color.md], [ai/functions.md], [ai/system_service/__init__.md], [ai/system_service/launcher.md], [ai/system_service/runner.md]
