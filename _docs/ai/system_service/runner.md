## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| runner | /ai/system_service/runner.py |

This component is the primary entry point for running the AI service in a persistent, managed manner. Its core responsibility is to initialize the service environment—setting up necessary paths, loading credentials from a service-specific environment file, and ensuring the service runs reliably across different operating systems. It handles the complex logic of service supervision, ensuring the main server process restarts automatically upon failure.

This file acts as the service controller layer, bridging the initial configuration setup with the actual execution of the server logic found in [ai/system_service/launcher.md]. It manages state persistence (logging and status files) and implements robust crash recovery mechanisms, particularly tailored for Windows service execution models versus standard Linux daemon behavior.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ai_root` | Function | Resolves the absolute path to the AI root directory, defaulting to `~/Ai` if no specific directory is provided via arguments or environment variables. |
| `env_file` | Function | Constructs the full path to the service-specific environment file (`service.env`) within the AI root. |
| `logs_dir` | Function | Constructs the full path to the system logs directory within the AI root. |
| `read_env_file` | Function | Reads key-value pairs from a specified environment file, handling comments, quotes, and export prefixes. |
| `prepare` | Function | Prepares the complete service environment by merging system defaults, runtime environment variables from [ai/system_service/launcher.md], and settings from the service environment file. On Windows, it initiates the supervisor. |
| `rotate_log` | Function | Manages log file size by renaming the current log to `.1` if it exceeds `LOG_MAX_BYTES`. |
| `should_give_up` | Function | Determines if the service should cease restarting based on the number of crashes within a defined time window. |
| `write_state` | Function | Writes the current operational state (e.g., PIDs, restart count) to the service status JSON file. |
| `read_state` | Function | Reads the last known operational state from the service status JSON file. |
| `supervise` | Function | The main supervisory loop. It continuously runs the server command, handles clean shutdowns, and restarts the server after a crash, respecting crash limits. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `supervise` function implements a watchdog pattern. It repeatedly executes the server command, captures its exit code, and if the code is non-zero, it records the crash time. It checks the crash history against `MAX_CRASHES` within `CRASH_WINDOW` before giving up. The `prepare` function orchestrates environment loading by merging system defaults, `launcher.RUNTIME_ENV`, and file-based settings.
- **Side Effects:** The code extensively interacts with the filesystem (reading/writing `service.env`, `service.json`, and `service.log`). It spawns external processes using `subprocess.Popen` to run the server. On Windows, it utilizes `ctypes` to interact with the kernel32 API to create a job object (`_kill_on_close_job`) and hide the console (`_hide_console`).
- **Error Handling:** `read_env_file` catches `OSError` when reading the environment file, returning an empty dictionary. `write_state` and `read_state` catch `OSError` or `ValueError` during file operations to prevent service failure due to I/O issues. The `supervise` loop handles process termination codes explicitly.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_ASSISTANT_DIRECTORY` — Specifies the root directory for the AI service. Defaults to `~/Ai` if unset.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `subprocess`, `sys`, `time`, `datetime`, `pathlib`, `typing`, `ctypes` (Windows specific).
- **Internal:** [ai/system_service/launcher.py](/ai/system_service/launcher.md)
