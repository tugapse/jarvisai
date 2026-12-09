# LocalServerFinder (`ai/services/local_server.py`)

This file manages the logic for determining whether to use a locally running JARVIS server instance to handle model inference instead of loading the model locally.

## Look here to
- How to check if a specific model configuration is supported by a running server.
- How to change the default behavior of using a local server (`USE_LOCAL_SERVER`).
- How to find the first available server that can run a given model configuration.
- What the different activity states ("idle", "chats", "busy") mean for routing decisions.

## Not here
- The actual HTTP communication implementation: handled by `_http_get` using `httpx`.
- The process registry listing: retrieved via `ProcessManager.list_instances` from `ai/services/process_manager.py`.
- The loading of local model configurations: handled by `EngineManager.load_config` from `ai/services/engine_manager.py`.

## How it works
### Finding available servers
1. `LocalServerFinder` initializes by calling `self.instances()` (defaulting to `_registry_instances`) to get all running process instances.
2. It filters these instances using `servers()` to exclude the current process if it is running as a server, and only includes those marked as "server" with an endpoint.
3. The main routing logic is in `route()`, which iterates over these servers.
4. For each server, it calls `self.fetch(endpoint, "/api/health")` to check health and model status.
5. It checks if the server is a relay (`health.get("relay")`) and skips if true.
6. It determines the server's `state` using `activity_state()`.
7. If the server currently has the exact model (`same_model` returns True) and is not "busy", it returns a `ServerRoute` with `switch=False`.
8. If the server is "idle" and the required model is in its `available` list, it returns a `ServerRoute` with `switch=True` and `on_busy="wait"`.
9. If no suitable server is found after checking all instances, `route()` returns `None`.

### Creating a JARVIS client configuration
1. The `client_config()` function takes a server registry entry, the model key, and local model properties.
2. It deep copies the local model properties and updates them with the server's `base_url`, `session_folder`, and a unique `session_id()` derived from the CLI process.
3. It conditionally adds `on_busy` and overrides `n_ctx`/`max_new_tokens`/`vision` if the server's listing (`entry`) provides them.

## Changing it
### Modifying server discovery sources
1. Change the default instance source by passing a custom callable to `LocalServerFinder.__init__` instead of relying on `self._registry_instances`.
2. If you need to change how HTTP requests are made, override `self.fetch` in `LocalServerFinder.__init__` to use a different implementation than `self._http_get`.

### Changing the routing priority logic
1. Modify the conditions inside `LocalServerFinder.route()` to change the priority (e.g., prioritizing servers that are "chats" over "idle").
2. If you change the definition of a model key, update `model_key()` and ensure `same_model()` logic aligns with the new key structure.

## Contracts & pitfalls
- The `route()` method returns `None` if no suitable server is found, which signals the caller to load the model locally.
- `same_model()` relies on `find_config` to resolve model file identity; if this fails, it might incorrectly assume models are different.
- `activity_state()` relies on the server reporting activity strings starting with "idle" or "busy:".
- Token files are managed by `remove_stale_tokens()` which relies on `ProcessManager.is_process_running()` to clean up crashed servers.

## Configuration
USE_LOCAL_SERVER: Controls whether the system attempts to find a local server. Default is "auto".
