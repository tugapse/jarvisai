# LocalServerFinder (`src/ai/services/local_server.py`)

This file manages the logic for determining whether an inference request should be handled by a locally running JARVIS server instance or by loading the model directly within the current process.

## Look here to
- determine if a running JARVIS server can handle a specific model configuration
- understand the conditions under which a model is loaded locally versus routed to a server
- find out how to change the default behavior of using a local server (e.g., setting `USE_LOCAL_SERVER`)
- see how stale server tokens are cleaned up when processes crash

## Not here
- The specific API endpoints used by the JARVIS server (e.g., `/api/health`) are used but not defined here.
- The implementation details of the process registry are in [ai/services/process_manager.py](/ai/services/process_manager.md).
- The specific configuration loading mechanism for models is handled by [ai/services/model_orchestrator.py](/ai/services/model_orchestrator.md).

## How it works
### Finding available servers
1. `LocalServerFinder` initializes by calling `self.instances()` (defaulting to `_registry_instances`) to get all running process instances.
2. It filters these instances using `servers()` to exclude the current process if it is running as a server.
3. The `route` method iterates over these servers.
4. For each server, it calls `self.fetch(server["endpoint"], "/api/health")` to check health. If the health check fails or indicates a relay, it skips the server.
5. It checks the server's state using `activity_state()` and compares the server's current model (`current`) against the requested model (`key`) using `same_model`.
6. If the server has the model and is not busy, it returns a `ServerRoute` with `switch=False`.
7. If the server is idle or available but doesn't have the model, it returns a `ServerRoute` with `switch=True` and `on_busy="wait"`.
8. If no suitable server is found after checking all instances, `route` returns `None`, signaling local loading.

### Cleaning up stale tokens
1. `remove_stale_tokens` lists all files in the PID directory.
2. It checks if the file extension is `.token` and if the stem is a digit.
3. It uses `ProcessManager.is_process_running(int(stem))` to verify the process is active.
4. If the process is not running, the corresponding token file is deleted.

## Changing it
### Changing the server engine types
1. Modify the `SERVER_ENGINES` tuple in `src/ai/services/local_server.py`.
2. Ensure the model configuration passed to `route` uses one of the updated engine types.

### Adjusting server probing timeouts
1. Modify the `PROBE_TIMEOUT` constant in `src/ai/services/local_server.py`.
2. This affects how long `_http_get` waits for a response from a server endpoint.

## Contracts & pitfalls
- `same_model` relies on `find_config` being able to correctly load the local config for comparison.
- The logic in `route` prioritizes an existing, non-busy model match (`switch=False`) over a model switch (`switch=True`).
- `activity_state` interprets server activity strings; changes to server reporting must align with this function.
- `remove_stale_tokens` assumes that any `.token` file whose PID is not running is stale and safe to delete.

## Configuration
USE_LOCAL_SERVER: Controls whether the system attempts to use a local JARVIS server. Defaults to "auto". Can be set to "never" to disable server usage entirely.
