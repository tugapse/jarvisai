# ai/cli/service.py (`ai/cli/service.py`)

This file provides the command-line interface logic for managing the Brain Server as a persistent background service on Linux (systemd) or Windows (Task Scheduler).

## Look here to
- how to install the Brain Server service, including options for boot time or printing the definition
- what commands are available to check the service status, start, stop, or uninstall it
- how to view the service logs, including following output or limiting line count
- where to find the configuration for host/port if the service is running
- how to force a service reinstallation over an existing one
- what environment variables the service relies on for correct operation

## Not here
- the definition of the service actions (e.g., "start", "stop") are listed in `ACTIONS` tuple.
- the actual service definition rendering is handled by `backend.render` in `ai/system_service/launcher.md`.
- the logic for determining the service backend (systemd vs. Task Scheduler) is in `ai/system_service/__init__.md` via `get_backend`.
- the logic for reading configuration from `config.json` is in `server_endpoint` and relies on `ai/functions.md` for output.

## How it works
### Service Command Execution Flow
1. The entry point is `service_command(prog, args, directory_manager)`.
2. It retrieves the `action` from `args.service_action`.
3. It calls `get_backend(root=root)` to determine the appropriate service manager.
4. If `action` is "install" and `args.service_print` is true, it renders the service definition using `backend.render(service_launch(), boot=args.service_boot)` and exits.
5. If `reason` from `backend.available()` is present, it exits with an error stating service management is unavailable.
6. If `action` is "logs", it calls `backend.logs(lines=args.service_lines, follow=args.service_follow)` and exits.
7. If `action` is "status", it calls `backend.status()` and then `_print_status` before exiting.
8. If `action` is "install", it calls `_install` and exits.
9. If `status.installed` is false and the action is not "install", it errors out.
10. If `action` is "uninstall", it calls `backend.uninstall()`.
11. If `action` is "start", "restart", or "enable", it first checks if anything answers on the server port using `probe(url)`. If something answers and the service is not active, it errors out. Otherwise, it calls `getattr(backend, action)()` and prints a success message.
12. If `action` is "stop" or "disable", it calls `getattr(backend, action)()`.

### Installation Flow (`_install`)
1. Checks if the service is already installed and if `args.service_force` is false; if so, it errors.
2. Checks for missing server engine components using `server_engine_missing()`.
3. If the service is installed and active, it calls `backend.stop()`.
4. It creates the launch object via `service_launch()` and installs the service using `backend.install(launch, boot=args.service_boot)`, storing the location in `where`.
5. If `args.service_no_start` is true, it notes that the service was not started.
6. Otherwise, it checks if `probe(url)` returns a result. If so, it warns that another server is running and does not start the service.
7. If no other server is found, it calls `backend.start()`.
8. It checks for missing environment variables by comparing `missing_env_vars()` against variables read from `runner.read_env_file(env_path)` and warns the user if any are missing.

## Changing it
### Modifying Service Actions
1. Update the `ACTIONS` tuple with the desired new action name and description.
2. Add a corresponding command definition in `register` using `add_command(actions, new_action, text, usage="%(prog)s")`.
3. Implement the new logic within `service_command` by checking `if action == "new_action":` and calling the appropriate backend method or implementing custom logic.

### Changing Installation Behavior
1. Modify the arguments added to the "install" command in `register` (e.g., adding a new flag).
2. Update the logic within `_install` to check for the new argument (`args.new_flag`).
3. If the new flag dictates a different behavior (e.g., skipping service start), adjust the conditional flow in `_install`.

## Contracts & pitfalls
- The service relies on `config.json` (read in `server_endpoint`) for `SERVER_HOST` and `SERVER_PORT`; changes here require running `ai service restart`.
- If the service is installed but not active, and `probe(url)` returns a result, starting the service will fail with an error message.
- The service assumes that if `ai service install` is run without `--force`, it will not overwrite an existing installation.
- Environment variables must be explicitly set in the service's environment file (`runner.env_file(root)`) if they are needed by the service, as shell environment variables are not automatically inherited by the service process.

## Configuration
No configuration.
