## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| LocalServerFinder | /ai/services/local_server.py |

This component is responsible for intelligently determining whether a requested model inference should be handled by a locally running, dedicated JARVIS server instance or if the model must be loaded directly by the current process. It achieves this by querying a process registry and communicating with active servers to check their current operational status and available models.

It acts as a critical routing layer within the application architecture, sitting between the request initiation logic and the actual model execution. It delegates model configuration lookups to [ai/services/model_orchestrator.md] and relies on [ai/services/process_manager.md] to discover available server processes.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `model_key()` | Function | Generates a canonical, filesystem-friendly string key from a model name, stripping extensions. |
| `server_mode()` | Function | Parses the `USE_LOCAL_SERVER` setting from a configuration object to determine the operational mode (AUTO or NEVER). |
| `is_server_engine()` | Function | Checks if a given model configuration dictionary specifies an engine type that is supported for server sharing (gguf, causal_lm, seq2seq_lm). |
| `same_model()` | Function | Determines if the model represented by a local configuration matches the model currently loaded or available on a remote server, considering file paths and types. |
| `activity_state()` | Function | Interprets the activity string reported by a server to classify its state as "idle", "chats", or "busy". |
| `session_id()` | Function | Generates a unique session identifier based on the current process ID and timestamp for CLI requests. |
| `client_config()` | Function | Constructs a standardized `jarvis` client configuration dictionary, embedding necessary server endpoints and session details into the model properties. |
| `ServerRoute` | Class | Data structure holding the necessary information (server endpoint, model key, switching policy) to route a request to a specific server. |
| `LocalServerFinder` | Class | The primary interface for finding and routing requests to the most appropriate local JARVIS server instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `LocalServerFinder.route` method iterates through discovered servers, first checking if the server is healthy and not a relay. It then checks if the server is currently running the exact model or if it is idle and capable of loading the requested model. If a match is found, it returns a `ServerRoute`; otherwise, it returns `None`.
- **Side Effects:** The component performs network I/O via `httpx.get` when calling `_http_get` to query server health and model lists. It also interacts with the process registry via `ProcessManager.list_instances` to discover running servers.
- **Error Handling:** Network failures during server probing are caught and logged via `func.debug`, causing the iteration to continue to the next server. Configuration parsing errors in `server_mode` result in an error being logged via `func.error`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `copy`, `os`, `time`, `dataclasses`, `typing`, `httpx`
- **Internal:** [ai/functions.md] (as `func`), [ai/services/process_manager.md] (as `ProcessManager`), [ai/config.md] (as `ProgramSetting`), [ai/services/directory_manager.md] (as `DirectoryManager`), [ai/services/engine_manager.md] (as `EngineManager`), [ai/services/model_orchestrator.md] (as `ModelOrchestrator`)
