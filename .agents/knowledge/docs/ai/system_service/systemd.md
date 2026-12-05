# SystemdUserBackend (`src/ai/system_service/systemd.py`)

This file implements the `ServiceBackend` interface specifically for managing a JARVIS service as a systemd user service on Linux.

## Look here to
- How to generate the `jarvis.service` file content for a specific launch configuration.
- What commands are needed to enable or disable the JARVIS service using `systemctl`.
- How to check if the systemd user manager is available on the host system.
- Where to find the path for the generated service unit file (`jarvis.service`).
- How to check the current running status, PID, and restart count of the service.

## Not here
- The definition of the base service interface: see [ai/system_service/base.md](/ai/system_service/base.md).
- The structure of the `Launch` object used to define the service command: see [ai/system_service/launcher.md](/ai/system_service/launcher.md).
- The overall package structure: see [ai/system_service/__init__.md](/ai/system_service/__init__.md).

## How it works
### Rendering the Unit File
1. The `render` method constructs the service file content by combining `launch.environment` and `RUNTIME_ENV` (excluding `JARVIS_SERVICE`).
2. It formats the `ExecStart` command using `quote` to safely embed the command parts from `launch.command`.
3. It iterates over the sorted environment variables and uses `quote_env` to generate `Environment=` lines.
4. The resulting list of lines is joined by newlines to form the complete service unit string.

### Installing the Service
1. `install` first ensures the configuration directory exists using `self.directory.mkdir(parents=True, exist_ok=True)`.
2. It writes the output of `self.render(launch, boot)` to the `self.unit_path`.
3. It calls `self.systemctl("daemon-reload")` to make the new unit file known to systemd.
4. It calls `self.systemctl("enable", UNIT)` to enable the service.
5. If `boot` is true, it executes `loginctl enable-linger` for the user.

### Checking Service Status
1. `status` calls `self.systemctl("show", UNIT, ...)` to retrieve various status fields.
2. `parse_show` processes the raw output into a dictionary.
3. It checks if the service is installed by verifying `LoadState` or if `self.unit_path` exists.
4. It extracts `ActiveState`, `MainPID`, and checks `NRestarts` and `Result` for details.
5. It calls `self.linger()` to determine if the user session is configured for boot-time start.

### Retrieving Logs
1. `logs` constructs a `journalctl` command targeting the specific `UNIT`.
2. It accepts an optional `follow` flag to append `-f` to the command.
3. It executes the command using `subprocess.call` and handles `FileNotFoundError` if `journalctl` is missing.

## Changing it
### Changing the default service directory location
1. Modify the `unit_dir` function to accept a custom environment variable or path.
2. Update the `SystemdUserBackend.__init__` to respect this new configuration if provided.

### Altering service startup behavior (e.g., changing restart policy)
1. Modify the `render` method to change the hardcoded values for `Restart=on-failure`, `RestartSec=3`, or `TimeoutStopSec=30`.
2. If the policy needs to be dynamic, introduce a new parameter to `SystemdUserBackend.__init__` and use it in `render`.

### Adding a custom environment variable to the service
1. Update the `render` method to include the new key/value pair in the environment dictionary passed to `quote_env`.
2. Ensure the new variable is available in `RUNTIME_ENV` or passed via `launch.environment`.

## Contracts & pitfalls
- The service relies on `systemctl --user` being available; `available()` checks for this.
- The `render` method assumes `launch.command` parts are safe to be quoted by `quote` for `ExecStart`.
- `uninstall` relies on `systemctl disable --now` and `self.unit_path.unlink()` succeeding or failing gracefully.
- The `status` method relies on specific keys (`LoadState`, `ActiveState`, etc.) being present in the `systemctl show` output.
- `loginctl enable-linger` must be run by the user associated with the service for it to take effect.

## Configuration
No configuration.
