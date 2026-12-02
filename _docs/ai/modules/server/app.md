## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **app** | [src/ai/modules/server/app.py](/src/ai/modules/server/app.py) |

This component serves as the primary entry point and configuration hub for the FastAPI server application. Its core responsibility is to initialize the entire server ecosystem, wiring together essential services such as `SessionManager`, `PromptManager`, `ChatService`, and `BrainHub`. It defines the application's public API endpoints, handling requests for chat completions, health checks, and model management.

This file acts as the central controller for the server architecture. It integrates various specialized components—like routing modules from [ai/modules/server/routers/sessions.md](/ai/modules/server/routers/sessions.md) and [ai/modules/server/routers/prompts.md](/ai/modules/server/routers/prompts.md)—into the main `FastAPI` instance. It manages state by injecting managers and services into `app.state`, ensuring all parts of the application can access shared resources like the `BrainHub` and configuration.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `create_app(brain_hub: BrainHub, config: Dict[str, Any], modules: Any = None, auth: Any = None) -> FastAPI` | Function | Builds and configures the FastAPI app, wiring dependencies into app.state. |
| `chat_completions(request: Request, payload: ChatCompletionRequest)` | Function | Handles chat completions (streaming and non-streaming) by delegating to `ChatService`. |
| `health(request: Request)` | Function | Provides a health check endpoint detailing server status and available models. |
| `stats()` | Function | Returns token usage statistics for the currently loaded model via `BrainHub`. |
| `unload_model(request: Request, device: dict = Depends(require_device))` | Function | Frees the loaded model from memory, allowing the next request to load a different model. |
| `shutdown(background_tasks: BackgroundTasks, device: dict = Depends(require_device))` | Function | Initiates a graceful shutdown of the server and unloads the model for all clients. |
| `SameHostCORSMiddleware` | Class | Custom middleware that enforces CORS rules, allowing connections from the server's own hostname. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `create_app` function orchestrates the setup by instantiating managers and services based on configuration and dependency injection. It then mounts routers and applies middleware (`MIMETypeFixerMiddleware`, `SameHostCORSMiddleware`) to the FastAPI instance. The `chat_completions` endpoint delegates execution to `ChatService` after logging the request details.
- **Side Effects:** The code interacts with the filesystem via `Path(func.get_root_directory())` when initializing `SessionManager` and `PromptManager`. It interacts with the network via FastAPI's HTTP request handling and CORS middleware. The `unload_model` function uses `asyncio.to_thread` to perform memory-intensive operations on the `BrainHub`.
- **Error Handling:** `chat_completions` raises `HTTPException` if `chat_service` is unconfigured. `unload_model` raises `HTTPException` (409 Conflict) if the agent or model is currently busy. The `shutdown` endpoint raises `HTTPException` (501) if no shutdown handler is available.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_ALLOWED_ORIGINS` — A list of allowed origins for CORS, used by `_allowed_origins` to configure `CORSMiddleware`. Defaults to `["http://localhost:4200", "http://127.0.0.1:4200"]` if not set in configuration.

**Module Dependencies:**
- **Standard/External:** `pathlib`, `json`, `asyncio`, `urllib.parse`, `fastapi`, `fastapi.responses`, `fastapi.staticfiles`, `fastapi.middleware.cors`, `typing`, `secrets`.
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/modules/server/schemas.md](/ai/modules/server/schemas.md), [ai/modules/server/middleware.md](/ai/modules/server/middleware.md), [ai/modules/server/services/session_manager.md](/ai/modules/server/services/session_manager.md), [ai/modules/server/services/prompt_manager.md](/ai/modules/server/services/prompt_manager.md), [ai/modules/server/services/chat.md](/ai/modules/server/services/chat.md), [ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md), [ai/modules/server/services/frontend.md](/ai/modules/server/services/frontend.md), [ai/modules/server/services/auth.md](/ai/modules/server/services/auth.md), [ai/modules/server/routers/sessions.md](/ai/modules/server/routers/sessions.md), [ai/modules/server/routers/prompts.md](/ai/modules/server/routers/prompts.md), [ai/modules/server/routers/agent.md](/ai/modules/server/routers/agent.md), [ai/modules/server/routers/knowledge.md](/ai/modules/server/routers/knowledge.md), [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md), [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md)
