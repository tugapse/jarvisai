# Server Application Core (`src/ai/modules/server/app.py`)

This file is responsible for bootstrapping, configuring, and wiring together the entire FastAPI server application, including dependency injection for session management, prompt handling, chat services, and routing.

## Look here to
- Configure or change the root directories for sessions and system prompts.
- Modify the middleware stack (CORS, MIME type fixing) applied to the API.
- Understand how the `BrainHub` and `AuthService` are initialized and injected into `app.state`.
- Implement or modify the `/api/v1/chat/completions` endpoint logic.
- Change the behavior of the `/api/health` endpoint response structure.
- Adjust the allowed origins for CORS via `SERVER_ALLOWED_ORIGINS`.

## Not here
- The specific logic for handling chat completion requests: this is delegated to the `ChatService` ([ai/modules/server/services/chat.md](/ai/modules/server/services/chat.md)).
- The definition of request/response schemas: these are located in [ai/modules/server/schemas.md](/ai/modules/server/schemas.md).
- The specific routing logic for sessions, prompts, or agents: these are defined in their respective routers ([ai/modules/server/routers/sessions.md](/ai/modules/server/routers/sessions.md), etc.).
- The implementation of the authentication logic: this is handled by [ai/modules/server/services/auth.md](/ai/modules/server/services/auth.md).

## How it works
### Server Initialization Flow
1. The `create_app` function is called, taking `brain_hub`, `config`, `modules`, and `auth`.
2. Root directories (`SESSION_ROOT_DIR`, `PROMPT_ROOT_DIR`) are determined using `func.get_root_directory()`.
3. Legacy CLI sessions are moved into `SESSION_ROOT_DIR` via `move_legacy_cli_sessions`.
4. `FastAPI` instance is created.
5. Routers are included: `sessions_router`, `prompts_router`, `agent_router`, `knowledge_router`, and `auth_router`.
6. Core managers (`SessionManager`, `PromptManager`, `ChatService`, `AuthService`, `AgentRunService`, `AttachedSessionHub`) are instantiated using the provided dependencies and stored in `app.state`.
7. The `/api/v1/chat/completions` endpoint is defined, which calls `chat_service.chat_completion` after validating the `chat_service` instance.
8. The `/api/health` endpoint is defined, which reads status from `brain_hub` and `app.state`.
9. The `/api/v1/model/load` endpoint is defined, which calls `brain_hub.get_brain` within `asyncio.to_thread` and handles `ModelBusyError` (409) or `ModelNotFoundError` (404).
10. The `/api/v1/model/unload` endpoint is defined, which calls `brain_hub.unload_brain` within `asyncio.to_thread`, guarded by checks on `agent_service.busy` and `brain_hub.busy`.
11. The `/api/v1/shutdown` endpoint is defined, which executes a registered `stop` handler via `background_tasks`.
12. Frontend resolution occurs via `resolve_frontend`, and static files are mounted if a directory is found.
13. `MIMETypeFixerMiddleware` is added.
14. The `trusted_networks_only` middleware is added, which checks network permissions via `auth.check_network` and issues a `CLIENT_ID_COOKIE` if absent.
15. `SameHostCORSMiddleware` is added, enforcing CORS rules based on configured origins and the current request host.

### Chat Completion Request Flow
1. Request hits `/api/v1/chat/completions`.
2. `chat_service.chat_completion` is called, passing the payload and a viewer derived from the `Request` object.

## Changing it
### Changing the Model Loading/Unloading Behavior
1. Modify the `payload.on_busy` handling within the `load_model` endpoint to change the default behavior when a model is in use (e.g., changing from "wait" to "fail").
2. If changing the default behavior, ensure the `ModelBusyError` exception raised in `ai/modules/server/exceptions.py` reflects the new logic.
3. Verify the `unload_model` endpoint correctly checks `agent_service.busy` before proceeding.

### Modifying CORS Origins
1. Update the list of allowed origins in the `DEFAULT_ALLOWED_ORIGINS` variable.
2. Alternatively, update the `SERVER_ALLOWED_ORIGINS` setting in the configuration loaded via `ai/config.py`.
3. If using configuration, ensure the `_allowed_origins` function correctly handles the `config` dictionary structure.

## Contracts & pitfalls
- The `create_app` function relies on `func.get_root_directory()` being correctly set up by the environment.
- The `SameHostCORSMiddleware` relies on `contextvars.ContextVar` (`_request_host`) to correctly capture the host header for same-host checks.
- The `load_model` endpoint assumes that if `brain_hub.orchestrator.llm` is not `None`, the model is considered loaded.
- The `unload_model` endpoint strictly requires that neither the agent service nor the brain hub is busy to proceed.
- The `auth.check_network` middleware strictly enforces network restrictions; failure results in an immediate `JSONResponse` with the error status.

## Configuration
- `SERVER_ALLOWED_ORIGINS` (in `ai/config.py`): A list of allowed origins for CORS. Defaults to `["http://localhost:4200", "http://127.0.0.1:4200"]` if not set.
- `CLIENT_HEADER` (in `ai/modules/server/services/auth.py`): Used in CORS headers to specify required authorization headers.
- `CLIENT_ID_TTL` (in `ai/modules/server/services/auth.py`): Defines the expiration time for the `CLIENT_ID_COOKIE`.
