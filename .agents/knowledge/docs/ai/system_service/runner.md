# Service Runner (`src/ai/system_service/runner.py`)

This file manages the lifecycle of the AI service, acting as a supervisor that ensures the `ai server` process runs continuously, handles restarts upon crashes, and manages service environment setup.

## Look here to
- How to configure the `AI_ASSISTANT_DIRECTORY` for the service environment.
- What to change to alter the crash detection thresholds (`MAX_CRASHES`, `CRASH_WINDOW`).
- How to modify the command used to start the `ai server` process.
- Where to find the logic for the Windows supervisor behavior.
- How to adjust the delay between service restarts (`RESTART_DELAY`).

## Not here
- The definition of the `ai server` command: found in [ai/system_service/launcher.md](/ai/system_service/launcher.md).
- The structure of the service environment variables: defined in [ai/system_service/launcher.md](/ai/system_service/launcher.md).
- The logic for reading configuration from `service.env`: implemented in `read_env_file`.

## How it works
### Service Environment Preparation (Entry Point)
1. `prepare` is called, determining the `root` directory using `ai_root`.
2. The service environment is initialized by setting `AI_ASSISTANT_DIRECTORY` to the resolved `root`.
3. Environment variables from `launcher.RUNTIME_ENV` are merged into the environment.
4. Environment variables from `service.env` (read via `read_env_file`) are merged.
5. If `sys.platform == "win32"`, `sys.exit(supervise(root))` is called, starting the Windows supervisor loop.

### Continuous Server Supervision (Windows/Linux)
1. `supervise` is called, creating the necessary logs directory.
2. The `ai server` command (obtained from `launcher.server_command()`) is executed using `popen`.
3. If on Windows, `assign` is called to link the server process to a job object for automatic cleanup.
4. State is written to `service.json` recording the server PID and start time.
5. The process waits (`process.wait()`) for the server to exit.
6. If the exit code is 0, the service stops cleanly, and `supervise` returns 0.
7. If the exit code is non-zero (a crash), the current time is recorded in `crashes`.
8. `should_give_up` is checked; if true, or if `max_runs` is reached, `supervise` returns the exit code.
9. Otherwise, the process sleeps for `RESTART_DELAY` before looping to restart the server.

## Changing it
### Altering the Server Command
1. Modify the call to `launcher.server_command()` within `supervise` to use a different command list.
2. Ensure any necessary environment variables for the new command are set in `launcher.RUNTIME_ENV` or the `service.env`.

### Changing Crash Detection Logic
1. Modify `MAX_CRASHES` or `CRASH_WINDOW` constants at the top of the file.
2. If the logic needs to be more complex, modify `should_give_up` and ensure it correctly uses the `crash_times` list.

### Changing Log Rotation Behavior
1. Adjust `LOG_MAX_BYTES` constant.
2. Modify `rotate_log` if different file naming or retention logic is required.

## Contracts & pitfalls
- The service relies on `launcher.RUNTIME_ENV` providing baseline environment variables for the service to function.
- Windows execution requires the `_kill_on_close_job` mechanism to correctly manage the server process lifecycle via job objects.
- `read_env_file` assumes `KEY=VALUE` format; lines starting with `#` or missing `=` are ignored.
- The supervisor relies on `process.wait()` returning the correct exit code (0 for clean shutdown).

## Configuration
- `AI_ASSISTANT_DIRECTORY`: Controls the root directory for the AI service, defaults to `~/Ai` if not set in the environment.
- `RESTART_DELAY`: Controls the pause (in seconds) between service restarts upon a crash. Default is 3.
- `MAX_CRASHES`: The maximum number of crashes allowed within the crash window before the service gives up. Default is 5.
- `CRASH_WINDOW`: The time window (in seconds) used to count consecutive crashes. Default is 120.
- `LOG_MAX_BYTES`: The maximum size (in bytes) of `service.log` before rotation occurs. Default is 5242880 (5MB).
