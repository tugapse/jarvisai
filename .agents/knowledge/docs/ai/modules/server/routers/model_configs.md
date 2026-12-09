# ModelConfigRouter (`src/ai/modules/server/routers/model_configs.py`)

This file exposes API endpoints for reading, creating, updating, and deleting user-specific model configuration files, routing requests either locally or to a remote Brain Server.

## Look here to
- How do I change the timeout when relaying a model config request to the Brain Server?
- Where is the logic to force a model list refresh after a configuration change?
- How can I modify the behavior when a request is relayed to the Brain Server?
- What is the entry point for reading a specific model configuration by key?
- How do I ensure configuration changes trigger an audit log?

## Not here
- The core logic for reading/saving configurations is in [ai/modules/server/services/model_configs.md](/ai/modules/server/services/model_configs.md).
- Authentication checks are handled by [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).
- The list route for model configurations is located in [routers/prompts.py](/ai/modules/server/routers/prompts.md).

## How it works
### Local Execution Flow
1. Request arrives at `read_model_config`, `save_model_config`, `create_model_config`, or `delete_model_config`.
2. `_relay_url(request)` checks `request.app.state.brain_hub` to determine if a relay URL exists.
3. If `relay_url` is None, `_run` executes the corresponding local service function (e.g., `model_configs.read`) using `asyncio.to_thread`.
4. If the method is not "GET", `_forget_model_list(request)` is called to clear the relay cache.
5. The result is returned.

### Remote Relay Flow
1. Request arrives and `_relay_url(request)` finds a `relay_url` in `request.app.state.brain_hub`.
2. `_run` calls `_relay(relay_url, method, path, ...)` via `asyncio.to_thread`.
3. `_relay` retrieves the pairing token from `TokenStore().get(url)`.
4. It makes an HTTP request using `httpx.request` to the Brain Server URL, including the token in the Authorization header.
5. If the response status is 401, it raises an HTTPException 409 indicating the machine is not paired.
6. If the status is >= 400, it raises an HTTPException using the response details.
7. The successful JSON body is returned.

## Changing it
### Modifying the Relay Timeout
1. Change the value of `RELAY_TIMEOUT` in `src/ai/modules/server/routers/model_configs.py`.
2. This affects the `timeout` parameter used in `httpx.request` within `_relay`.

### Implementing a New Local Configuration Handler
1. Implement the new logic in `ai/modules/server/services/model_configs.py`.
2. Add a new endpoint function (e.g., `new_handler`) in `src/ai/modules/server/routers/model_configs.py`.
3. Call `_run` within the new endpoint, passing the new handler and appropriate arguments.

## Contracts & pitfalls
- The router assumes `request.app.state.brain_hub` exists and has a `relay_url` for relaying.
- If relaying, the machine must be paired with the Brain Server for the request to succeed (otherwise, a 409 is raised).
- Non-GET requests trigger `_forget_model_list`, which clears the `_relay_cache` on the Brain Hub state.
- `_relay` relies on `ai.services.remote_server.TokenStore` to retrieve the necessary pairing token.
- `ModelConfigError` exceptions raised by local services are translated into HTTPExceptions by `_run`.

## Configuration
No configuration.
