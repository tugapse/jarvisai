# JarvisServerModule (`src/ai/modules/server/server_module.py`)

This module wraps the JARVIS Brain Server, managing its lifecycle, including initialization of the FastAPI application and running the server in a background thread.

## Look here to
- How to configure the host and port for the Brain Server?
- Where is the logic to ensure the BrainHub is initialized correctly before starting the server?
- How to trigger a graceful shutdown of the server and unload models?
- How does the server handle publishing the local CLI token for unpaired use?
- What controls the logging level and access logging for Uvicorn?

## Not here
- The definition of the FastAPI application endpoints: handled by [ai/modules/server/app.md](/ai/modules/server/app.md).
- The core logic of the BrainHub itself: detailed in [ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md).
- The definition of the `HistoryManager`: found in [ai/services/history_manager.md](/ai/services/history_manager.md).

## How it works
### Initializing the Server
1. The `JarvisServerModule` is initialized with host and port.
2. `initialize` is called, which checks if `self._brain_hub` exists; if not, it creates a `BrainHub` instance, injecting the orchestrator.
3. `create_app` from [ai/modules/server/app.md](/ai/modules/server/app.md) is called to build the FastAPI application, passing the `BrainHub` and configuration.
4. The `shutdown` method is registered on the FastAPI app state.
5. Uvicorn configuration is set based on `func.LOCK_LOG`, and the `uvicorn.Server` is created.
6. `_publish_local_token` is called to set up local CLI access.

### Starting the Server Thread
1. `start` is called, which verifies `self._uvicorn_server` exists.
2. A new `threading.Thread` is created targeting `self._uvicorn_server.run` and set as a daemon thread.
3. The thread is started, and `self._server_thread.join()` is called, blocking until the thread completes (i.e., the server stops).

### Graceful Shutdown
1. `shutdown` is called, setting `self._uvicorn_server.should_exit = True`.
2. `_remove_local_token` is called to clean up the local token file.
3. If `self._brain_hub` exists, `self._brain_hub.unload_brain()` is called to release VRAM.

## Changing it
### Changing Server Binding Address
1. Modify the `host` parameter during `JarvisServerModule` instantiation.
2. Update the `host` parameter passed to `uvicorn.Config` within `initialize`.

### Modifying Logging Behavior
1. Change the conditional logic in `initialize` that sets `log_level` and `access_log` based on `func.LOCK_LOG`.

## Contracts & pitfalls
- The `start` method blocks execution via `self._server_thread.join()`, meaning the calling process must handle server termination externally if it needs to proceed immediately after calling `start()`.
- The `shutdown` method relies on `self._uvicorn_server.should_exit = True` to signal the running thread to stop.
- `_publish_local_token` uses `atexit.register` for cleanup upon process exit, which is separate from the explicit `shutdown()` call.
- The `initialize` method expects `self.kwargs` to potentially contain a pre-built `brain_hub` if the caller wants to inject one.

## Configuration
No configuration.
