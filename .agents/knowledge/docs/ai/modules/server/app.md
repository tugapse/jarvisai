# app.py (`src/ai/modules/server/app.py`)

This file is responsible for bootstrapping and configuring the entire FastAPI web server, wiring together all core services, routers, and middleware.

## Look here to
- How do I register a new API endpoint or router?
- Where are the core services like `SessionManager` and `ChatService` initialized and stored?
- How is the frontend static content served and configured?
- What are the specific endpoints for loading or unloading AI models?
- How is network access restricted via middleware?

## Not here
- The specific logic for handling chat completions is in the chat service ([ai/modules/server/services/chat.md]).
- The definition of request/response data structures is in the schemas ([ai/modules/server/schemas.md]).
- The logic for model loading/unloading is managed by the brain hub ([ai/modules/server/brain_hub.md]).

## How it works
### Initializing the Application
1. `create_app` is called, which first determines `SESSION_ROOT_DIR` and `PROMPT_ROOT_DIR` using `func.get_root_directory()`.
2. Legacy CLI sessions are moved into `SESSION_ROOT_DIR` via `move_legacy_cli_sessions`.
3. A `FastAPI` instance is created.
4. All routers (sessions, prompts, agent, etc.) are included into the `app` instance.
5. Core managers (`SessionManager`, `PromptManager`) and services (`ChatService`, `AgentRunService`) are instantiated using configuration and root directories.
6. These instantiated objects are attached to `app.state`.
7. The frontend is resolved using `resolve_frontend(config)`, and if a directory is found, static files are mounted at `/`.
8. `MIMETypeFixerMiddleware` is added.
9. The `trusted_networks_only` middleware is added, which checks network access and issues a `CLIENT_ID_COOKIE` if necessary.
10. `SameHostCORSMiddleware` is added to handle CORS policies.

### Handling Chat Completions
1. A request hits `/api/v1/chat/completions` or `/api/v1/chat`.
2. The `chat_completions` endpoint validates the `ChatCompletionRequest` payload.
3. It checks if `chat_service` is configured; otherwise, it raises a 500 error.
4. The request is delegated to `chat_service.chat_completion`, passing the request object for client identification.

### Health Check
1. A request hits `/api/health`.
2. The endpoint checks `brain_hub` to determine if an LLM is loaded.
3. It returns a dictionary containing server status, current model ID, and available models.

### Loading a Model
1. A request hits `/api/v1/model/load` with a `LoadModelRequest`.
2. The `require_device` dependency ensures the request is authorized.
3. It checks if the requested model is already loaded; if so, it returns immediately.
4. `asyncio.to_thread(brain_hub.get_brain, ...)` is called to perform the potentially long-running load operation off the event loop.
5. Exceptions (`ModelNotFoundError`, `ModelBusyError`, `ModelLoadError`) are caught and translated into appropriate HTTP exceptions.
6. `auth.audit` is called to log the load attempt.

### Unloading a Model
1. A request hits `/api/v1/model/unload` with `require_device`.
2. It checks if `agent_service.busy` or `brain_hub.busy` to prevent concurrent operations.
3. `asyncio.to_thread(brain_hub.unload_brain)` is called to free memory.
4. `auth.audit` is called to log the unload.

## Changing it
### Adding a new API Router
1. Create the new router file (e.g., `ai/modules/server/routers/new_feature.py`).
2. Import the new router in `create_app`.
3. Call `app.include_router(new_feature_router)` within `create_app`.

### Modifying CORS Origins
1. Update the `DEFAULT_ALLOWED_ORIGINS` list if the default Angular dev server origins need changing.
2. Alternatively, modify the configuration expected by `_allowed_origins` to read from a different setting in `ai/config.py`.

## Contracts & pitfalls
- The `create_app` function relies on `func.get_root_directory()` being correctly implemented in `ai/functions.py` to establish correct paths for sessions and prompts.
- The `chat_completions` endpoint assumes `chat_service` is available in `app.state`; failure to initialize it results in a 500 error.
- The `load_model` endpoint relies on `require_device` dependency to validate device access before attempting model operations.
- The `SameHostCORSMiddleware` relies on `_request_host` contextvar being correctly set and reset during the request lifecycle.

## Configuration
- `SERVER_ALLOWED_ORIGINS`: Controls the list of allowed CORS origins, read via `ai.config.ProgramSetting`. Default is `["http://localhost:4200", "http://127.0.0.1:4200"]`.
- `CLIENT_HEADER`: Used in CORS headers to allow specific custom headers for API requests.
