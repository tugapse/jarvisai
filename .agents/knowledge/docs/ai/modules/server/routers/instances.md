# Instances Router (`ai/modules/server/routers/instances.py`)

This file exposes an API endpoint to list all running JARVIS instances on the server, including server-specific metadata like PID and engine slot usage.

## Look here to
- find the endpoint for listing all active JARVIS processes
- determine how the server's engine slot usage is retrieved for the instance list
- see how the `uptime` and `activity_text` columns are calculated for running instances
- check the dependency required to access this instance listing API

## Not here
- The definition of what constitutes a "running instance" is in [ai/cli/ps.md](/ai/cli/ps.md).
- The authentication requirement for accessing this endpoint is handled by [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).
- The structure of the data returned by `running_instances()` is defined in [ai/cli/ps.md](/ai/cli/ps.md).

## How it works
### Listing all instances
1. The request hits the `/api/v1/instances` endpoint, which requires authentication via `require_device`.
2. `running_instances()` is called from `ai.cli.ps` to get all process registry entries.
3. For each instance, `format_uptime` is called using the instance's start time and the current time (`datetime.now()`) to calculate `uptime`.
4. `activity_text` is calculated for the instance using `ai.cli.ps.activity_text`.
5. The instance's `self` flag is set based on whether its PID matches the current server PID (`os.getpid()`).
6. The code attempts to retrieve the engine slot usage (`slot`) from the application state's `brain_hub` via `hub.slot_usage()`; if this fails, `slot` defaults to `None`.
7. The final response returns the list of processed instances, the server PID, and the determined slot usage.

## Changing it
### Modifying instance data enrichment
1. Modify the logic within `list_instances` to include new fields in the returned dictionary.
2. Ensure any new field calculation relies on data available in the `inst` dictionary or the `request` object.
3. If the new field requires external state, ensure the `brain_hub` access logic is updated to handle the new dependency or exception path.

## Contracts & pitfalls
- The endpoint requires successful authentication via `require_device`.
- The retrieval of `slot` relies on `request.app.state.brain_hub` existing and having a functional `slot_usage()` method; failure results in `slot` being `None`.
- The `self` flag is strictly determined by comparing the instance PID against the current process ID (`os.getpid()`).

## Configuration
No configuration.
