# JarvisServerModule (`src/ai/modules/server/server_module.py`)

This file wraps the JARVIS Brain Server, managing the lifecycle of the FastAPI application, the underlying BrainHub, and the Uvicorn server thread.

## Look here to
- How to configure the host and port for the Brain Server API.
- Where to hook into the server shutdown process to unload models.
- How to ensure the server starts in a non-blocking thread.
- How the local CLI token is generated and managed upon startup.

## Not here
- The definition of the FastAPI endpoints themselves: handled in [ai/modules/server/app.md](/ai/modules/server/app.md).
- The logic for model management within the server: handled by [ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md).
- The core logging utilities: found in [ai/functions.md](/ai/functions.md).

## How it works
### Initializing the Server
1. `JarvisServerModule.__init__` sets up host, port, and initializes internal state variables.
2. `JarvisServerModule.initialize` is called, which checks if `self._brain_hub` exists; if not, it creates a `BrainHub` instance, injecting the orchestrator.
3. `create_app` is called from [ai/modules/server/app.md](/ai/modules/server/app.md) to build the FastAPI app, passing the `BrainHub` and configuration.
4. The `shutdown` method is registered on `self._fastapi_app.state`.
5. `_publish_local_token` is called to set up local CLI authentication tokens.
6. Uvicorn configuration is created using `uvicorn.Config`, respecting `func.LOCK_LOG` for log level and access logging.
7. `self._uvicorn_server` is instantiated.

### Starting the Server Thread
1. `JarvisServerModule.start` checks if `self._uvicorn_server` is set.
2. A new `threading.Thread` is created, targeting `self._uvicorn_server.run`.
3. The thread is started and joined, allowing the server to run concurrently.

### Graceful Shutdown
1. `JarvisServerModule.shutdown` is called, setting `self._uvicorn_server.should_exit = True`.
2. `_remove_local_token` is called to clean up the local token file.
3. `self._brain_hub.unload_brain()` is called to release model VRAM.
4. Internal references (`_brain_hub`, `_fastapi_app`) are set to `None`.

## Changing it
### Changing Server Bind Address or Port
1. Modify the `host` and `port` arguments passed to `JarvisServerModule.__init__`.
2. Ensure the calling code passes these values correctly during module instantiation.

### Modifying Uvicorn Logging Behavior
1. Change the conditional logic within `JarvisServerModule.initialize` that sets `log_level` and `access_log` based on `func.LOCK_LOG`.

### Implementing Custom Shutdown Logic
1. Override `JarvisServerModule.shutdown` to execute custom cleanup steps before calling `self._brain_hub.unload_brain()`.
2. If custom cleanup is needed, ensure `self._remove_local_token()` is called before or after your logic.

## Contracts & pitfalls
- The server must be initialized via `initialize` before `start` is called, or `start` will error.
- The `shutdown` method must be called to ensure `_brain_hub.unload_brain()` runs and VRAM is released.
- The `_publish_local_token` relies on `os.getpid()` for token uniqueness; failure to write the token results in the CLI needing manual pairing.
- The server thread is set as `daemon=True`, meaning it will not prevent program exit if the main thread terminates unexpectedly.

## Configuration
No configuration.
