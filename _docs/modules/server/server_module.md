## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| JarvisServerModule | [modules/server/server_module.py](/modules/server/server_module.py) |

This component serves as the primary wrapper and lifecycle manager for the JARVIS Brain Server. Its core responsibility is to encapsulate the setup, execution, and graceful shutdown of the FastAPI-based API server, ensuring it operates asynchronously without blocking the main application thread. It manages the integration between the core logic engine (`BrainHub`) and the network interface (`FastAPI`/`uvicorn`).

Architecturally, `JarvisServerModule` functions as a high-level service controller. It orchestrates the initialization of the `BrainHub` using configuration and orchestrator objects, configures the `FastAPI` application via [ai.modules.server.app.create_app](/ai/modules/server/app.md), and then launches the entire stack within a dedicated `threading.Thread`. It adheres to the standard JARVIS module lifecycle defined by [ai.modules.base_module.BaseModule](/ai/modules/base_module.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisServerModule.__init__` | Method | Initializes the server module configuration, setting default host/port and initializing internal state variables. |
| `JarvisServerModule.initialize` | Method | Performs the setup: instantiates or retrieves the `BrainHub`, creates the `FastAPI` application, and configures the `uvicorn.Server`. |
| `JarvisServerModule.start` | Method | Starts the Uvicorn server in a daemonized background thread, allowing the main process to continue execution. |
| `JarvisServerModule.get_instance` | Method | Returns the active `BrainHub` instance managed by the server module. |
| `JarvisServerModule.shutdown` | Method | Initiates a graceful shutdown sequence, stopping the Uvicorn server and instructing the `BrainHub` to unload its resources. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The initialization process involves dependency injection of the `BrainHub` and configuration into the `create_app` function. The `start` method spawns a `threading.Thread` targeting `self._uvicorn_server.run()`. The `shutdown` method sets `should_exit = True` on the Uvicorn server instance and calls `unload_brain()` on the `BrainHub`.
- **Side Effects:** Interacts with the network (via Uvicorn/FastAPI), spawns a new thread (`threading.Thread`), and mutates internal state (`self._brain_hub`, `self._fastapi_app`, etc.).
- **Error Handling:** The `start` method checks if `self._uvicorn_server` is set; if not, it logs an error via `func.error("Cannot start server: Not initialized.")` and returns.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `typing`, `uvicorn`, `fastapi`
- **Internal:** [ai.functions](/ai/functions.md), [ai.services.history_manager.HistoryManager](/ai/services/history_manager.md), [ai.modules.base_module.BaseModule](/ai/modules/base_module.md), [ai.modules.server.brain_hub.BrainHub](/ai/modules/server/brain_hub.md), [ai.modules.server.app.create_app](/ai/modules/server/app.md)