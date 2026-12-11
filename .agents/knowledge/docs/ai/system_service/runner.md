# Runner Service (`src/ai/system_service/runner.py`)

This file manages the lifecycle of the AI server process, acting as a supervisor that ensures the server runs continuously, handles restarts upon crashes, and manages service environment setup.

## Look here to
- How to configure the service root directory (`service_root`) when starting the service.
- Where to find the logic for automatically restarting the `ai server` after it crashes.
- How to modify the crash detection thresholds (`MAX_CRASHES`, `CRASH_WINDOW`) for service failure.
- How to read or write the service state, including PIDs, via `service.json`.

## Not here
- The specific command used to launch the server: defined in `ai/system_service/launcher.py` ([ai/system_service/launcher.md](/ai/system_service/launcher.md)).
- The core logic of the AI server itself: this file only launches it.
- The definition of the service environment variables: these are merged from `launcher.RUNTIME_ENV` and `service.env`.

## How it works
### Service Initialization Flow
1. `prepare` is called, determining the `root` directory using `ai_root`.
2. The service environment is constructed by merging `os.environ`, `launcher.RUNTIME_ENV`, and variables read from `service.env` located at `env_file(root)`.
3. If running on Windows (`sys.platform == "win32"`), `sys.exit(supervise(root))` is called, initiating the Windows supervisor loop.
4. If running on Linux, `prepare` returns, allowing the calling process (e.g., systemd) to manage the service.

### Supervisor Loop Flow (Windows/Crash Handling)
1. `supervise` ensures the logs directory exists and rotates the log file using `rotate_log`.
2. The `ai server` command is executed via `subprocess.Popen` within a loop.
3. The process PID is recorded in `service.json` via `write_state`.
4. If the process exits with code 0, the service stops cleanly, and `supervise` returns 0.
5. If the process exits with a non-zero code, the crash time is recorded in `crashes`.
6. `should_give_up` checks if the crash rate exceeds `MAX_CRASHES` within `CRASH_WINDOW`. If so, `supervise` returns the exit code.
7. Otherwise, the loop pauses for `RESTART_DELAY` seconds before restarting the server.

## Changing it
### Adjusting Crash Recovery Behavior
1. Modify `RESTART_DELAY` to change the pause time between server restarts.
2. Modify `MAX_CRASHES` or `CRASH_WINDOW` to change the threshold for declaring the service permanently failed.
3. If changing the crash logic, ensure `write_state` and `should_give_up` correctly reflect the new failure state before returning.

### Changing the Service Environment Source
1. Modify `ai_root` to change the default location resolution (e.g., changing the fallback from `~/Ai` to another path).
2. Modify `read_env_file` if the format of `service.env` needs to change (e.g., supporting a new comment style).
3. Ensure `prepare` correctly calls `read_env_file` with the correct path derived from `ai_root`.

## Contracts & pitfalls
- The service relies on `launcher.server_command()` from [ai/system_service/launcher.md](/ai/system_service/launcher.md) to determine the exact command to run.
- On Windows, the supervisor uses `_kill_on_close_job` to ensure the server process is terminated when the supervisor task ends.
- The state file (`service.json`) must be writable in the logs directory for status checks to work.
- The log rotation (`rotate_log`) only keeps one previous log file (`service.log.1`).

## Configuration
RESTART_DELAY: Controls the delay in seconds between server restarts upon a crash. Default: 3.
MAX_CRASHES: The maximum number of crashes allowed within the crash window before giving up. Default: 5.
CRASH_WINDOW: The time window in seconds used to count crashes. Default: 120.
LOG_MAX_BYTES: The maximum size of `service.log` before rotation occurs. Default: 5242880 (5MB).
