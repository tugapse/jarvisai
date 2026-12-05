# WindowsTaskBackend (`src/ai/system_service/windows_task.py`)

This file implements the `ServiceBackend` interface for managing the AI server process using the Windows Task Scheduler, specifically defining the "JARVIS" task.

## Look here to
- How to generate the XML definition for the JARVIS task when running as a standard user versus when using a boot trigger.
- Where to find the path to the service log file (`ai.system_service.runner.LOG_NAME`).
- How to query the current status of the JARVIS task using `schtasks` and PowerShell.
- How to programmatically start, stop, or restart the JARVIS task.

## Not here
- The definition of the core service logic or the supervisor process itself ([ai/system_service/runner.md](/ai/system_service/runner.md)).
- The structure of the `Launch` object used to define the executable and arguments ([ai/system_service/launcher.md](/ai/system_service/launcher.md)).
- The base contract for service backends ([ai/system_service/base.md](/ai/system_service/base.md)).

## How it works
### Task Availability Check
1. `WindowsTaskBackend.available()` calls `self.schtasks("/Query", "/?")` to check if the task exists.
2. If `ServiceError` is caught, it returns "schtasks was not found."

### Task Definition Rendering
1. `WindowsTaskBackend.render(launch, boot)` constructs the XML structure for the Task Scheduler.
2. If `boot` is True, it uses `<BootTrigger>` and sets `logon` to "S4U".
3. If `boot` is False, it uses `<LogonTrigger>` with the user's identity and sets `logon` to "InteractiveToken".
4. The final XML is generated using `subprocess.list2cmdline(launch.arguments)` for argument escaping.

### Task Installation
1. `WindowsTaskBackend.install(launch, boot)` generates the XML using `render()`.
2. It writes the XML to a temporary file.
3. It executes `self.schtasks("/Create", "/TN", TASK, "/XML", path, "/F")`.
4. If `boot` is True and creation fails, it raises a `ServiceError` indicating the need for elevation.
5. The temporary file is cleaned up in the `finally` block.

### Task Status Retrieval
1. `WindowsTaskBackend.status()` executes a PowerShell command using `_STATUS_SCRIPT` to query task state, last run time, and result.
2. If PowerShell fails, it falls back to checking task existence via `schtasks("/Query", "/TN", TASK, check=False)`.
3. If PowerShell succeeds, it parses the JSON output.
4. It checks the `state` for `active` status and retrieves restart counts from `service_runner.read_state(self.root)` if the task is active.

## Changing it
### Changing the Task Name
1. Update the constant `TASK` at the top of the file.
2. Update the `_STATUS_SCRIPT` string to reflect the new task name.
3. Update the `RegistrationInfo` description within `WindowsTaskBackend.render()` if necessary.

### Modifying Task Scheduler Settings
1. Modify the XML structure within `WindowsTaskBackend.render()` to change settings like `<RestartOnFailure>` or `<ExecutionTimeLimit>`.
2. Ensure that any changes to the XML structure are reflected in the corresponding `install` logic if validation is required.

## Contracts & pitfalls
- The task relies on `schtasks` being available in the system PATH for all operations.
- The `status()` method relies on PowerShell being available to correctly parse task metadata; failure results in a partial status report.
- The `install()` method requires elevated privileges if `boot=True` is passed, as indicated by the error handling.
- The `stop()` and `restart()` methods rely on `time.sleep(2)` to allow the supervisor to release the port after the task is ended.

## Configuration
No configuration.
