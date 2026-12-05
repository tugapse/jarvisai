# ServerControl (`src/ai/services/server_control.py`)

This file manages communication with a local JARVIS server instance, providing methods to check status, load models, and unload models via its API.

## Look here to
- How do I find the correct local server instance if multiple are running?
- What is the flow for loading a model, including handling busy states?
- How do I check the health and activity of a running JARVIS server?
- Where is the logic to ensure the CLI has the correct local token for protected routes?
- How can I test the server interaction without hitting a real server?

## Not here
- The definition of a running server registry: handled by [ai/services/local_server.md](/ai/services/local_server.md).
- The specific HTTP request implementation used: defaults to `httpx.request` but can be overridden in `ServerControl.__init__`.

## How it works
### Finding the target server
1. Call `ServerControl.find(target=...)` or `ServerControl.find(finder=...)`.
2. `pick_server` is called to select one server from the list provided by `LocalServerFinder().servers()`.
3. If no servers exist, `ServerControlError` is raised.
4. If a `target` (port or endpoint URL) is provided, `pick_server` filters the list; if none match, `ServerControlError` is raised.
5. If multiple servers exist and no `target` is given, `ServerControlError` is raised.
6. If exactly one server exists, it is returned.

### Checking Server Status
1. An instance of `ServerControl` is created, which resolves the local token via `read_local_token(server)` if not provided.
2. `status()` calls `self._call("GET", "/api/health")`.
3. If the response is not a dict, `ServerControlError` is raised.
4. The server's activity line from the registry (`self.server.get("activity")`) is appended to the health response.

### Loading a Model
1. `load(model, on_busy)` validates `on_busy` against `ON_BUSY`.
2. `self._call("POST", "/api/v1/model/load", ...)` is executed with `protected=True`.
3. If the server returns a status code >= 400, `ServerControlError` is raised, potentially including token refusal details if status is 401.

### Unloading a Model
1. `unload()` calls `self._call("POST", "/api/v1/model/unload", ..., protected=True)`.
2. The call uses a specific timeout of 120.0 seconds.

## Changing it
### Changing the default busy handling for model loading
1. Modify the `ON_BUSY` tuple in `src/ai/services/server_control.py` to include new states.
2. Update the validation logic within `ServerControl.load` to accept the new states.

### Modifying the server selection logic
1. Adjust the filtering or error messages within `pick_server` in `src/ai/services/server_control.py` to change how servers are matched against a `target`.

## Contracts & pitfalls
- The `ServerControl` instance relies on `read_local_token(server)` succeeding if no token is provided, which requires the server to be running under the same user context.
- Protected routes (`load`, `unload`) require the `self.token` to be present; otherwise, `ServerControlError` is raised indicating an older server version.
- `_call` assumes that if the server returns a JSON body on failure (status >= 400), the key `"detail"` exists, or it falls back to the response text or status code.
- `pick_server` strictly enforces that either zero or exactly one server is running unless a specific `target` is provided.

## Configuration
No configuration.
