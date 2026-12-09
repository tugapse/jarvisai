# ai/cli/service.py (`ai/cli/service.py`)

This file provides the command-line interface for managing the Brain Server as a persistent background service on Linux (systemd) or Windows (Task Scheduler).

## Look here to
- How do I install or uninstall the Brain Server service?
- What command should I use to check the service status or logs?
- How do I force a service restart after modifying `config.json`?
- Where is the logic to determine the server's network endpoint (`server_endpoint`)?
- How can I print the service unit definition without installing it?

## Not here
- The core logic for running the AI server itself is managed by the service backend ([ai/system_service/__init__.md](/ai/system_service/__init__.md)).
- The definition of the service backend kind (e.g., systemd vs. Windows) is handled by ([ai/system_service/__init__.md](/ai/system_service/__init__.md)).
- The actual server health check logic is in `probe` and `describe_health`, which rely on network calls.

## How it works
### Service Command Entry Point
1. The entry point is `service_command(prog, args, directory_manager)`.
2. It retrieves the `service_action` from `args`.
3. It determines the service `backend` using `get_backend(root=root)`.
4. If `service_print` is true and the action is "install", it renders the service launch definition and exits.
5. If `backend.available()` returns a reason, it exits, indicating service management is unavailable.
6. If the action is "logs", it calls `backend.logs(...)` and exits.
7. If the action is "status", it calls `_print_status` and exits based on `status.active`.
8. If the action is "install", it calls `_install(...)` and exits.
9. If the action is "uninstall", it calls `backend.uninstall()` and exits.
10. If the action is "start", "restart", or "enable", it checks if a server is already answering via `probe(url)`. If so, it errors out. Otherwise, it calls the appropriate method on `backend` and exits.

### Installation Flow (`_install`)
1. Checks if the service is already installed and if `args.service_force` is false; exits if true.
2. Checks for missing server engine dependencies (`server_engine_missing()`).
3. If the service is installed and active, it calls `backend.stop()`.
4. It generates the launch configuration using `service_launch()`.
5. It installs the service using `backend.install(launch, boot=args.service_boot)`, which returns the installation path (`where`).
6. It prints success messages, noting if it was started immediately or if it requires manual start (if `args.service_no_start` is true or if `probe(url)` is true).
7. It checks for environment variable discrepancies between the shell and the service environment using `missing_env_vars()` and `runner.read_env_file(env_path)`.

## Changing it
### Modifying Service Boot Behavior
1. Update the `service_boot` argument handling in `register` to accept new flags.
2. Modify the call to `backend.install` within `_install` to pass the new boot flags.
3. Update the logic in `_install` to reflect the new autostart behavior when printing status.

### Changing Service Actions
1. Add a new tuple to the `ACTIONS` list defining the new action and its description.
2. Add a corresponding command definition in `register` using `add_command`.
3. Implement the new logic within `service_command` by adding a new `elif action == "new_action":` block, calling the appropriate backend method.

## Contracts & pitfalls
- The service relies on `config.json` (read by `server_endpoint`) for `SERVER_HOST` and `SERVER_PORT`. Changes require running `ai service restart`.
- If `status.installed` is true and `args.service_force` is false, installation is blocked.
- If a server is already answering on the expected port (`probe(url)` returns non-None), starting the service will fail with an error.
- Environment variables set in the shell must be explicitly added to the file specified by `runner.env_file(root)` for the service to see them.

## Configuration
No configuration.
