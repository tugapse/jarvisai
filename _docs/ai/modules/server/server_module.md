## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| JarvisServerModule | /ai/modules/server/server_module.py |

This component encapsulates the entire functionality for running the JARVIS Brain Server, acting as the primary interface layer for external requests. Its core responsibility is to initialize, manage, and host the underlying AI processing logic via a FastAPI web server, ensuring that the complex brain operations are accessible over HTTP.

This module serves as a high-level service wrapper within the application architecture. It coordinates the initialization of the `BrainHub` (which handles the core AI logic) and integrates it with the web framework provided by [ai/modules/server/app.md]. It adheres to the standard module lifecycle defined in [ai/modules/base_module.md] to ensure proper startup and graceful shutdown.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisServerModule` | Class | Wrapper for the JARVIS Brain Server, managing lifecycle and hosting. |
| `initialize` | Method | Initializes the server, setting up the `BrainHub` and the FastAPI application instance. |
| `start` | Method | Starts the Uvicorn server in a dedicated daemon thread to prevent blocking the main program flow. |
| `get_instance` | Method | Returns the active `BrainHub` instance managed by the server module. |
| `shutdown` | Method | Gracefully stops the running API server and unloads the associated model resources from the `BrainHub`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `initialize` method first checks if the `BrainHub` is already provided; otherwise, it constructs one using the provided configuration and orchestrator. It then uses `create_app` from [ai/modules/server/app.md] to build the FastAPI application, injecting the `BrainHub` and setting a custom shutdown handler. The `start` method spawns a new `threading.Thread` targeting the Uvicorn server's run method.
- **Side Effects:** Interacts with the network via Uvicorn to host the API server. It also mutates external state by calling `self._brain_hub.unload_brain()` during shutdown.
- **Error Handling:** The `start` method checks if `self._uvicorn_server` is initialized before attempting to start, logging an error if it is not.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `typing`, `uvicorn`, `fastapi`
- **Internal:** [ai/functions.md], [ai/services/history_manager.py], [ai/modules/base_module.md], [ai/modules/server/brain_hub.md], [ai/modules/server/app.md]
