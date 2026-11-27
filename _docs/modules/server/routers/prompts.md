## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **prompts.py** | [modules/server/routers/prompts.py](/modules/server/routers/prompts.py) |

This component defines the API endpoints for managing prompts within the server. Its primary responsibility is to expose CRUD operations (Create, Read, Update, Delete) for prompt files, allowing clients to interact with saved prompt configurations via HTTP requests. It handles request validation, authorization checks, and delegates the actual file system or data management to the `prompt_manager`.

This router acts as the primary controller layer for prompt-related functionality. It integrates with the application state (`request.app.state`) to access services like `prompt_manager` and `brain_hub`. It relies on dependency injection, specifically `require_device` from [ai/modules/server/routers/auth/auth.md](/ai/modules/server/routers/auth.md), to enforce device authorization before executing prompt management logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_prompts` | Function | Retrieves a list of saved prompts, optionally filtered by a sub-folder. Accepts `Request` and optional `prompt_folder`. |
| `get_prompt_content` | Function | Retrieves the content of a specific prompt file given its full path. Accepts `Request` and `prompt_path`. |
| `get_model_configs` | Function | Lists all known model configurations managed by the server, optionally filtered by a folder. Accepts `Request` and optional `folder`. |
| `create_prompt` | Function | Creates a new prompt file using data provided in the payload. Accepts `Request` and `PromptCreateRequest`. |
| `update_prompt_content` | Function | Overwrites the content of an existing prompt file. Accepts `Request`, `prompt_path`, and `PromptUpdateRequest`. |
| `delete_prompt` | Function | Deletes a specific prompt file identified by its path. Accepts `Request` and `prompt_path`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router functions primarily act as middleware, extracting necessary state (like `prompt_manager` or `brain_hub`) from the `Request` object. They then call specific methods on these managers (`list_prompts`, `read_prompt`, `create_prompt`, etc.). The logic involves wrapping these calls in `try...except` blocks to translate specific service-layer exceptions (e.g., `PromptNotFoundError`, `PromptInvalidPathError`) into appropriate HTTP status codes (404, 400) for the client.
- **Side Effects:** Reads and writes to the filesystem are delegated to the `prompt_manager` service. It interacts with the application state (`request.app.state`) to retrieve configured managers.
- **Error Handling:** Catches `PromptInvalidPathError` (400), `PromptNotFoundError` (404), `PromptAccessError` (500), and general `Exception` (500) to ensure consistent HTTP error responses are returned to the client.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`, `fastapi`
- **Internal:** [ai/modules/server/routers/auth/auth.md](/ai/modules/server/routers/auth.md), [ai/modules/server/schemas/schemas.md](/ai/modules/server/schemas/schemas.md), [ai/modules/server/services/prompt_manager.md](/ai/modules/server/services/prompt_manager.md)