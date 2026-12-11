# SystemdUserBackend (`src/ai/system_service/systemd.py`)

This file implements the `ServiceBackend` interface to manage the Jarvis service as a user-level systemd service on Linux.

## Look here to
- How to generate the `jarvis.service` file content for a specific launch configuration.
- What commands are needed to enable or disable the service using `systemctl`.
- How to check if the systemd user manager is available on the host system.
- How to ensure the service starts automatically at boot, even before a user logs in.
- How to retrieve the current operational status (active, PID, restarts) of the service.

## Not here
- The definition of the base service interface: `ai/system_service/base.md`.
- The structure of the service launch parameters: `ai/system_service/launcher.md`.
- The overall package structure: `ai/__init__.md`.

## How it works
### Rendering the service unit file
1. The `render` method constructs the service file content by combining the base unit structure with environment variables from `launch.environment` and `RUNTIME_ENV`.
2. It uses `quote` and `quote_env` helpers to correctly escape values for `ExecStart` and `Environment=` directives.
3. The resulting string is written to the unit path defined by `unit_dir()`.

### Installing the service
1. `install` first ensures the configuration directory exists using `self.directory.mkdir(parents=True, exist_ok=True)`.
2. It calls `self.render` to get the service content and writes it to `self.unit_path`.
3. It executes `systemctl("daemon-reload")` to make the new unit available.
4. It calls `self.systemctl("enable", UNIT)` to activate the service definition.
5. If `boot` is true, it calls `self.run(["loginctl", "enable-linger", self.user])` to enable lingering sessions.

### Checking service status
1. `status` calls `self.systemctl("show", UNIT, ...)` to fetch detailed status information.
2. `parse_show` processes the raw output into a dictionary.
3. It checks `LoadState` and `ActiveState` to determine installation and activity.
4. It calls `self.linger()` to check the lingering status via `loginctl`.
5. It returns a `ServiceStatus` object containing all gathered details.

### Retrieving logs
1. `logs` constructs a command using `journalctl --user -u UNIT`.
2. It executes this command using `subprocess.call`, optionally appending `-f` for following logs.

## Changing it
### Modifying the service startup command
1. Update the command list passed to `launch.command` in `ai/system_service/launcher.md`.
2. Ensure the new command arguments are correctly escaped using `quote` within `SystemdUserBackend.render`.

### Changing service restart behavior
1. Modify the `Restart=on-failure` or `RestartSec=3` lines within `SystemdUserBackend.render`.
2. If changing restart logic, verify that the service exits with code 0 upon clean shutdown, as expected by `Restart=on-failure`.

### Changing the service configuration directory
1. Modify the logic within `unit_dir` to point to a different configuration path.
2. Update any calling code that relies on the default path, though this class handles path resolution internally.

## Contracts & pitfalls
- The service relies on `systemctl` and `loginctl` being available in the system PATH for `available()` and `install()` to succeed.
- `render` assumes `launch.command` is a list of strings that can be joined by spaces and quoted correctly for `ExecStart`.
- `status()` relies on `systemctl show` returning specific keys (`LoadState`, `ActiveState`, etc.); failure to return these results in default/null values.
- The `uninstall` method attempts to unlink the unit file but handles `FileNotFoundError` silently.

## Configuration
No configuration.
