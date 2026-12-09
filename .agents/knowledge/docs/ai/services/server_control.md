# ServerControl (`src/ai/services/server_control.py`)

This file manages communication with a local JARVIS server instance, providing methods to check server status, load models, and unload models via HTTP requests.

## Look here to
- How do I find the correct local JARVIS server instance if multiple are running?
- What is the flow for loading a model onto the server, and how is the busy state handled?
- How do I check the health and activity status of a running JARVIS server?
- What is the mechanism for authenticating requests to a local server?
- Where is the logic to select a specific server by port or endpoint URL?

## Not here
- The definition of a running server registry is in [ai/services/local_server.md](/ai/services/local_server.md).
- The core HTTP request implementation used by default is imported from `httpx` (used in `ServerControl.__init__`).
- The definition of the server's activity status is retrieved from the server's registry entry (`self.server.get("activity")`).

## How it works
### Finding the Server
1. Call `ServerControl.find(target, finder)`:
    a. If `finder` is provided, use its `servers()` method to get the list of servers. Otherwise, instantiate `LocalServerFinder()` and call `servers()`.
    b. Call `pick_server` on the list of servers, using `target` if provided.
    c. `pick_server` checks for zero servers (raises `ServerControlError`), checks for a specific `target` (raises `ServerControlError` if not found), or checks for multiple servers (raises `ServerControlError` if more than one exists).
    d. Return the selected server dictionary to `ServerControl.__init__`.

### Initializing ServerControl
1. `ServerControl.__init__` receives the server dictionary.
2. It sets `self.endpoint` by stripping trailing slashes from the server's endpoint.
3. It determines `self.token`: if `token` is provided, use it; otherwise, call `read_local_token(server)` to fetch it.
4. It sets `self._request` to `httpx.request` unless a custom `request` callable is passed.

### Executing a Server Request
1. Call `ServerControl._call(method, path, body, timeout, protected)`:
    a. Set default headers, including `X-Jarvis-Client: cli`.
    b. If `protected` is true, it verifies `self.token` exists; if not, it raises `ServerControlError`.
    c. If protected, it adds `Authorization: Bearer {self.token}` to headers.
    d. Execute the request using `self._request` to `{self.endpoint}{path}`.
    e. If an exception occurs during the request, it raises `ServerControlError`.
    f. If the response status code is $\ge 400$:
        i. Attempt to extract a `detail` from the JSON response; fallback to response text or HTTP status code.
        ii. If status code is 401, append a specific message to the detail.
        iii. Raise `ServerControlError` with the endpoint and detail.
    g. If successful, return `response.json()`.

### Loading a Model
1. Call `ServerControl.load(model, on_busy)`:
    a. Validate `on_busy` against `ON_BUSY`.
    b. Call `self._call("POST", "/api/v1/model/load", {"model": model.strip(), "on_busy": on_busy}, timeout=None, protected=True)`.

### Unloading a Model
1. Call `ServerControl.unload()`:
    a. Call `self._call("POST", "/api/v1/model/unload", timeout=120.0, protected=True)`.

## Changing it
### Changing the default request library
1. Modify `ServerControl.__init__` to accept a different default request function instead of importing `httpx` internally.
2. Update the default assignment for `self._request` to use the new function.

### Altering server selection logic
1. Modify `pick_server` to change how `target` is matched (e.g., change the endpoint matching logic or port extraction).
2. Ensure any related error messages in `ServerControlError` are updated if the selection logic changes behavior.

## Contracts & pitfalls
- The server token must be present and valid for any request where `protected=True` is used.
- `pick_server` strictly enforces that zero or exactly one server must be running unless a specific `target` is provided.
- `_call` assumes that if the server returns a status code $\ge 400$, it will either return a JSON body with a "detail" key or have a readable text body.
- The `load` method requires `on_busy` to strictly match one of the values in `ON_BUSY` ("wait", "fail", "force").

## Configuration
No configuration.
