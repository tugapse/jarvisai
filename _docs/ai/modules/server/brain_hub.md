## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| BrainHub | /src/ai/modules/server/brain_hub.py |

This component serves as the central control plane for the AI server, managing the lifecycle of loaded language models, coordinating session history, and mediating requests between clients and the underlying LLM engines. Its primary responsibility is to ensure that only one model is active at a time, handling complex state transitions like model swapping, idle unloading, and managing concurrent access requests.

The `BrainHub` acts as the core service layer, sitting above the specific orchestration and persistence components. It utilizes [ai/services/model_orchestrator.py] to handle the actual model loading/inference, [ai/services/history_manager.py] for session persistence, and [ai/services/process_manager.py] to report its operational state. It also supports a relay mode, allowing it to interface with remote AI services via [ai/services/model_orchestrator.py] when configured with a `relay_url`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelLease` | Class | Represents a single use of a loaded model. Its `release()` method signals the hub to decrement the active usage count. |
| `BrainHub` | Class | Manages the core AI brain functionality, including model orchestration, session history management, and state control. |
| `BrainHub.new_history` | Function | Initializes a fresh history structure dictionary for a new session. |
| `BrainHub.route_memory` | Function | Instructs the [ai/services/history_manager.py] to hot-swap the active JSON file context. |
| `BrainHub.add_history_message` | Function | Adds messages to the history in memory and immediately saves the updated state to the active JSON file. |
| `BrainHub.load_history_from_json` | Function | Loads a specific JSON file into the current history state, handling validation and decoding errors. |
| `BrainHub.save_history_to_json` | Function | Saves the current in-memory history state to the specified JSON file. |
| `BrainHub.get_timestamp` | Function | Generates a standardized ISO format timestamp string for history entries. |
| `BrainHub.model_key` | Function | Generates the canonical, lowercased key used to identify a model configuration. |
| `BrainHub.agent_running` | Property | Boolean indicating if a web agent run is currently using the model. |
| `BrainHub.busy` | Property | Boolean indicating if any chat generation or agent run is currently using the loaded model. |
| `BrainHub.add_cancel_hook` | Function | Registers a callable that cancels long-running work for a forced swap. |
| `BrainHub.acquire` | Function | Loads the specified model and takes a lease on it in one atomic step, returning a `ModelLease`. |
| `BrainHub.stop_generation_for` | Function | Stops the generation held by a `ModelLease` if it is the sole user of the model. |
| `BrainHub.unload_brain` | Function | Frees the active model, clearing the hub state regardless of engine unload success. |
| `BrainHub.idle_unload_seconds` | Function | Determines the idle time threshold after which the loaded model should be unloaded. |
| `BrainHub.unload_if_idle` | Function | Unloads the model if it has been idle past the configured limit and is not currently in use. |
| `BrainHub.start_idle_unloader` | Function | Starts the background thread responsible for periodically checking and unloading idle models. |
| `BrainHub.stop_idle_unloader` | Function | Signals the background thread to terminate the idle unloading process. |
| `BrainHub.is_loadable` | Function | Checks if a given configuration data structure represents a locally loadable engine rather than a remote client. |
| `BrainHub.has_vision` | Function | Checks if a model configuration supports image input (vision). |
| `BrainHub.list_model_configs` | Function | Returns a list of all known model configurations, including metadata like loadability and vision support. |
| `BrainHub._relay_get` | Function | Internal helper to perform HTTP GET requests to the remote relay URL. |
| `BrainHub.relay_health` | Function | Checks the health status of the remote Brain Server. |
| `BrainHub._remote_model_configs` | Function | Fetches and caches the list of available models from the remote Brain Server. |
| `BrainHub._relay_config` | Function | Generates a configuration dictionary for use in relay mode, pointing to the remote server. |
| `BrainHub.list_available_models` | Function | Returns a list of model keys that are locally loadable. |
| `BrainHub.get_stats` | Function | Extracts usage metrics (token counts, context window) from the active model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `BrainHub` manages state transitions around model availability. When `acquire` is called, it checks for existing usage (`self.busy`). If busy, it enters a waiting loop (`_wait_until_idle`) based on the `on_busy` policy (`wait`, `fail`, or `force`). If swapping is necessary, it ensures the old model is unloaded (`unload_brain`) before the new one is loaded via `ModelOrchestrator.load`. Idle unloading is managed by a background thread that periodically checks `_last_activity` against the configured timeout.
- **Side Effects:** Interacts with the filesystem (reading/writing JSON history via `load_history_from_json` and `save_history_to_json`), interacts with the network (via `httpx` in `_relay_get` for relay mode), and spawns background threads (`_idle_thread` in `start_idle_unloader`). It also mutates the global state tracked by [ai/services/process_manager.py] via `ProcessManager.set_state`.
- **Error Handling:** Catches `json.JSONDecodeError` and general exceptions during history loading, defaulting to a fresh state. It raises `ModelNotFoundError` if a requested model key is unknown, and `ModelLoadError` if the engine fails to load a configuration. It handles model busy scenarios by raising `ModelBusyError` if the configured policy is `fail` or if the wait times out.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_IDLE_UNLOAD_MINUTES` — Defines the duration (in minutes) after which an unused model will be automatically unloaded. Defaults to 15 minutes if unset or invalid.

**Module Dependencies:**
- **Standard/External:** `threading`, `time`, `weakref`, `typing`, `json`, `datetime`, `httpx`
- **Internal:** [ai/config.md] (for `ProgramConfig`, `ProgramSetting`), [ai/functions.md] (for `func`), [ai/services/history_manager.py] (for `HistoryManager`), [ai/services/model_orchestrator.py] (for `ModelOrchestrator`), [ai/services/engine_manager.py] (for `EngineManager`), [ai/modules/server/exceptions.md] (for `ModelBusyError`, etc.), [ai/services/process_manager.py] (for `ProcessManager`)
