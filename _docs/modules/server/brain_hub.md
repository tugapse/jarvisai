## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **BrainHub** | [modules/server/brain_hub.py](/modules/server/brain_hub.py) |

This component serves as the central coordination hub for the AI server, managing the lifecycle of loaded language models, maintaining session history, and orchestrating interactions between the core LLM engine and persistent storage. Its primary responsibility is to ensure that only one model is active at a time, handling complex state transitions like swapping models while requests are in flight.

Architecturally, `BrainHub` acts as the primary controller layer. It interfaces with [ai.services.model_orchestrator.ModelOrchestrator](/ai/services/model_orchestrator.md) to handle model loading/unloading, [ai.services.history_manager.HistoryManager](/ai/services/history_manager.md) for session persistence, and [ai.services.process_manager.ProcessManager](/ai/services/process_manager.md) to report its operational state. It also manages background tasks like idle model unloading.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelLease` | Class | Represents a single use of a loaded model; ensures model release upon context exit. |
| `BrainHub` | Class | Manages core AI brain functionality, including model orchestration, session history management, and state control. |
| `BrainHub.new_history` | Method | Initializes a fresh history structure dictionary for a new session. |
| `BrainHub.route_memory` | Method | Instructs the History Manager to hot-swap the active JSON file context. |
| `BrainHub.add_history_message` | Method | Adds messages to the history in memory and immediately saves the state to the active JSON file. |
| `BrainHub.load_history_from_json` | Method | Loads a specific JSON file into the current history state, handling validation and errors. |
| `BrainHub.save_history_to_json` | Method | Saves the current in-memory history state to the specified JSON file. |
| `BrainHub.get_timestamp` | Method | Generates a standardized ISO format timestamp string for history entries. |
| `BrainHub.model_key` | Static Method | Generates the canonical, lowercased key for a model identity. |
| `BrainHub.agent_running` | Property | True while a web agent run uses the model; chat requests are refused meanwhile. |
| `BrainHub.busy` | Property | True while any chat generation or agent run uses the loaded model. |
| `BrainHub.add_cancel_hook` | Method | Registers a callable that cancels long-running work for a forced swap. |
| `BrainHub.acquire` | Method | Loads a model and takes a lease on it atomically, respecting busy policies. |
| `BrainHub.stop_generation_for` | Method | Signals the engine to stop a generation associated with a lease if it is the sole user. |
| `BrainHub.unload_brain` | Method | Frees the active model, clearing the hub state. |
| `BrainHub.idle_unload_seconds` | Method | Determines the idle time threshold for model unloading based on configuration. |
| `BrainHub.unload_if_idle` | Method | Unloads the model if it has been idle for the configured duration and is not in use. |
| `BrainHub.start_idle_unloader` | Method | Starts the background thread responsible for periodic idle model unloading. |
| `BrainHub.stop_idle_unloader` | Method | Stops the background idle unloading thread. |
| `BrainHub.is_loadable` | Static Method | Checks if a given configuration data represents a locally loadable engine rather than a remote client. |
| `BrainHub.has_vision` | Static Method | Checks if a model configuration supports image input (vision). |
| `BrainHub.list_model_configs` | Method | Lists all known model configurations, including local and remote relay models. |
| `BrainHub._relay_get` | Method | Internal helper to perform HTTP GET requests to the relay server. |
| `BrainHub.relay_health` | Method | Checks the health status of the remote Brain Server. |
| `BrainHub._remote_model_configs` | Method | Retrieves and caches the list of models from the remote Brain Server. |
| `BrainHub._relay_config` | Method | Generates a configuration dictionary for relay mode, pointing to the remote server. |
| `BrainHub.list_available_models` | Method | Returns a list of model keys that are locally loadable. |
| `BrainHub.get_stats` | Method | Extracts usage statistics from the currently active model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `BrainHub` manages state transitions using a `threading.RLock` and `threading.Condition`. Model acquisition (`acquire`) involves checking the current state (`busy`, `_swap_target`) and potentially blocking via `_idle.wait_for` based on the `on_busy` policy (`wait`, `fail`, `force`). If a swap is necessary, the current model is unloaded via `unload_brain` before the new model is loaded via `orchestrator.load`. Idle unloading runs in a separate daemon thread, periodically checking if the time since `_last_activity` exceeds the configured limit.
- **Side Effects:** The code interacts heavily with the filesystem (reading/writing JSON history files via `load_history_from_json` and `save_history_to_json`). It interacts with the network via `httpx` when operating in relay mode (`_relay_get`, `relay_health`, `_remote_model_configs`). It spawns a background thread (`_idle_thread`) for periodic maintenance. It mutates the global state managed by `ProcessManager` via `ProcessManager.set_state`.
- **Error Handling:** It raises `ModelNotFoundError` if a model key cannot be found locally or remotely. It raises `ModelLoadError` if configuration loading or engine initialization fails. It raises `ModelBusyError` if a requested model is in use and the `on_busy` policy is `fail` or if the wait times out. File operations catch `json.JSONDecodeError` and `FileNotFoundError` (implicitly via `os.path.exists`) to ensure a fresh state is initialized upon corruption.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramConfig` — Used to retrieve global settings, such as `SERVER_IDLE_UNLOAD_MINUTES`.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `time`, `weakref`, `typing`, `httpx`, `json`, `datetime`.
- **Internal:** [ai.functions.func](/ai/functions.md), [ai.config.ProgramConfig](/ai/config.md), [ai.services.history_manager.HistoryManager](/ai/services/history_manager.md), [ai.services.model_orchestrator.ModelOrchestrator](/ai/services/model_orchestrator.md), [ai.services.engine_manager.EngineManager](/ai/services/engine_manager.md), [ai.modules.server.exceptions.ModelBusyError](/ai/modules/server/exceptions.md), [ai.modules.server.exceptions.ModelLoadError](/ai/modules/server/exceptions.md), [ai.services.process_manager.ProcessManager](/ai/services/process_manager.md).