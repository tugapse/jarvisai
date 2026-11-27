## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **app.py** | [modules/server/app.py](/modules/server/app.py) |

This component is the primary entry point and configuration factory for the FastAPI server application. Its main responsibility is to initialize, wire together, and configure all necessary services, managers, and routers required for the entire backend system to function, including session management, prompt handling, chat inference, and authentication.

It serves as the central controller for the API layer, orchestrating dependencies such as [BrainHub](/modules/server/brain_hub.md), [SessionManager](/modules/server/services/session_manager.md), and [PromptManager](/modules/server/services/prompt_manager.md). It exposes several critical endpoints for external interaction, such as `/api/v1/chat/completions` and `/api/health`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_app(brain_hub: BrainHub, config: Dict[str, Any], modules: Any = None, auth: Any = None) -> FastAPI` | Function | Builds and configures the FastAPI app, wiring dependencies into app.state. Takes the BrainHub, configuration, module registry, and optional AuthService as input. |
| `chat_completions(request: Request, payload: ChatCompletionRequest)` | Function | Handles chat completions (streaming and non-streaming) by delegating to the configured `ChatService`. |
| `health(request: Request)` | Function | Provides a health check endpoint, returning server status, loaded model information, and available model configurations. |
| `stats()` | Function | Returns token usage statistics for the currently loaded model via the `BrainHub`. |
| `unload_model(request: Request, device: dict = Depends(require_device))` | Function | Frees the currently loaded model from memory, requiring device authentication. |
| `shutdown(background_tasks: BackgroundTasks, device: dict = Depends(require_device))` | Function | Initiates a graceful server shutdown, unloading the model and stopping background tasks, requiring device authentication. |
| `SameHostCORSMiddleware` | Class | Custom middleware that extends `CORSMiddleware` to allow requests originating from the server's own hostname, ensuring cookie compatibility. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `create_app` function initializes the FastAPI instance, sets up root directories for sessions and prompts, and instantiates all core managers and services (e.g., `SessionManager`, `ChatService`). It then mounts routers for different functional areas (`sessions_router`, `prompts_router`, etc.). Middleware is added to enforce network trust and handle CORS policies.
- **Side Effects:** Reads from the filesystem via `Path(func.get_root_directory())` to establish session and prompt directories. Interacts with the network via FastAPI endpoints. Mutates application state (`app.state`) by storing initialized services. Calls external services like `auth.audit` for logging actions.
- **Error Handling:** Raises `HTTPException` for unconfigured services (e.g., in `chat_completions`), resource contention (e.g., in `unload_model` if `agent_service.busy` or `brain_hub.busy`), and improper shutdown availability.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramSetting.SERVER_ALLOWED_ORIGINS` — Used to determine the list of allowed CORS origins; defaults to `DEFAULT_ALLOWED_ORIGINS` if not specified in the config.

**Module Dependencies:**
- **Standard/External:** `pathlib`, `json`, `asyncio`, `contextvars`, `urllib.parse`, `fastapi`, `fastapi.responses`, `fastapi.staticfiles`, `fastapi.middleware.cors`, `typing`, `secrets`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.modules.server.schemas.ChatCompletionRequest](/ai/modules/server/schemas.md), [ai.modules.server.schemas.UpdateSessionRequest](/ai/modules/server/schemas.md), [ai.modules.server.schemas.PromptCreateRequest](/ai/modules/server/schemas.md), [ai.modules.server.schemas.PromptUpdateRequest](/ai/modules/server/schemas.md), [ai.modules.server.middleware.MIMETypeFixerMiddleware](/ai/modules/server/middleware.md), [ai.modules.server.services.session_manager.SessionManager](/ai/modules/server/services/session_manager.md), [ai.modules/server/services/session_manager.SessionInvalidPathError](/ai/modules/server/services/session_manager.md), [ai/modules/server/services/session_manager.SessionNotFoundError](/ai/modules/server/services/session_manager.md), [ai/modules/server/services/prompt_manager.PromptManager](/ai/modules/server/services/prompt_manager.md), [ai/modules/server/services/prompt_manager.PromptInvalidPathError](/ai/modules/server/services/prompt_manager.md), [ai/modules/server/services/prompt_manager.PromptNotFoundError](/ai/modules/server/services/prompt_manager.md), [ai/modules/server/services/prompt_manager.PromptAccessError](/ai/modules/server/services/prompt_manager.md), [ai/modules/server/services/chat.ChatService](/ai/modules/server/services/chat.md), [ai/modules/server/brain_hub.BrainHub](/ai/modules/server/brain_hub.md), [ai/modules/server/services/frontend.API_LEVEL](/ai/modules/server/services/frontend.md), [ai/modules/server/routers.sessions.router](/ai/modules/server/routers/sessions.md), [ai/modules/server/routers.prompts.router](/ai/modules/server/routers/prompts.md), [ai/modules/server/routers.agent.router](/ai/modules/server/routers/agent.md), [ai/modules/server/routers.knowledge.router](/ai/modules/server/routers/knowledge.md), [ai/modules/server/routers.auth.router](/ai/modules/server/routers/auth.md), [ai/modules/server/services/auth.AuthService](/ai/modules/server/services/auth.md), [ai/modules/server/services/agent_runs.AgentRunService](/ai/modules/server/services/agent_runs.md)