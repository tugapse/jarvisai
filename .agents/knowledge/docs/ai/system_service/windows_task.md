# WindowsTaskBackend (`src/ai/system_service/windows_task.py`)

This file implements the `ServiceBackend` interface to manage the AI server process using the Windows Task Scheduler, specifically targeting the "JARVIS" task.

## Look here to
- How to configure the Task Scheduler task to run on system boot versus user logon.
- Where to find the path to the service log file for the JARVIS task.
- How to programmatically start, stop, or enable the JARVIS Task Scheduler task.
- What the specific XML structure for the Task Scheduler definition looks like for a given launch configuration.
- How to check the current state (running, enabled, last run time) of the JARVIS task.

## Not here
- The definition of the `ServiceBackend` interface itself ([ai/system_service/base.md]).
- The logic for running the core AI service, which is managed by the supervisor ([ai/system_service/runner.md]).
- The structure of the `Launch` object used to define the executable and arguments ([ai/system_service/launcher.md]).
- The general AI root directory calculation ([ai/system_service/runner.md]).

## How it works
### Task Availability Check
1. `WindowsTaskBackend.available()` calls `self.schtasks("/Query", "/?")` to check if the `JARVIS` task exists.
2. If `schtasks` raises a `ServiceError`, it returns "schtasks was not found."

### Task Definition Rendering
1. `WindowsTaskBackend.render(launch, boot)` constructs the XML definition for the Task Scheduler task.
2. It determines the trigger type (`<LogonTrigger>` or `<BootTrigger>`) and logon type (`InteractiveToken` or `S4U`) based on the `boot` flag.
3. It escapes the user, executable, and arguments before embedding them into the XML structure.

### Task Installation
1. `WindowsTaskBackend.install(launch, boot)` generates the XML string via `render`.
2. It writes the XML to a temporary file.
3. It calls `self.schtasks("/Create", "/TN", TASK, "/XML", path, "/F")` to create the task.
4. If `boot` is true and creation fails, it raises a `ServiceError` indicating the need for elevation.
5. The temporary file is cleaned up in a `finally` block.

### Task Status Retrieval
1. `WindowsTaskBackend.status()` executes a PowerShell command using `_STATUS_SCRIPT` to query the task state.
2. If PowerShell fails, it falls back to checking existence via `schtasks("/Query", "/TN", TASK, check=False)`.
3. If successful, it parses the JSON output to determine `state`, `enabled`, and checks the supervisor state via `service_runner.read_state(self.root)` if the task is active.

### Task Logging
1. `WindowsTaskBackend.logs(lines, follow)` reads the log file located at `self.log_path`.
2. It prints the last `lines` entries or enters a loop to stream new lines if `follow` is true.

## Changing it
### Changing the Task Scheduler Trigger Type
1. Modify the `boot` parameter passed to `install` or `render`.
2. If changing from logon to boot, ensure the calling code handles the elevated prompt requirement mentioned in the docstring.
3. If changing the trigger, verify the corresponding `<LogonTrigger>` or `<BootTrigger>` XML section in `render` is updated correctly.

### Modifying Task Scheduler Settings
1. Adjust the XML structure within `WindowsTaskBackend.render` under the `<Settings>` block.
2. If changing restart behavior, ensure the `RestartOnFailure` interval and count are updated in the XML string.
3. If changing the execution command, update the `<Command>` and `<Arguments>` within the `<Actions>` block in `render`.

## Contracts & pitfalls
- The task name is hardcoded as `TASK = "JARVIS"`.
- The `install` method requires the calling environment to handle elevation if `boot=True` is passed, as the Task Scheduler creation requires elevated rights for boot triggers.
- The `status` method relies on PowerShell being available; if unavailable, it falls back to a less detailed check.
- The `restart` method includes a fixed `time.sleep(2)` delay to allow the port to free up after the supervisor shuts down the job object.
- The log path is constructed using `service_runner.logs_dir(self.root)` and `service_runner.LOG_NAME`.

## Configuration
No configuration.
