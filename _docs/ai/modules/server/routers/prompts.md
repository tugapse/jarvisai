## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Prompts Router | /ai/modules/server/routers/prompts.py |

This component serves as the primary API endpoint router for managing prompts within the application. It exposes RESTful endpoints allowing clients to retrieve, create, update, and delete prompt files, providing a structured interface for prompt lifecycle management.

This router acts as a controller layer, mediating HTTP requests and responses. It delegates the core business logic—such as file reading, writing, and validation—to the [Prompt Manager](/ai/modules/server/services/prompt_manager.md). It relies on schemas defined in [PromptCreateRequest](/ai/modules/server/schemas.md) and [PromptUpdateRequest](/ai/modules/server/schemas.md), and enforces authorization via [require_device](/ai/modules/server/routers/auth.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_prompts` | Function | Retrieves a list of saved prompts, optionally filtered by a sub-folder. |
| `get_prompt_content` | Function | Retrieves the content of a specific prompt file identified by its full path. |
| `get_model_configs` | Function | Lists all known model configurations available in the server's BrainHub. |
| `create_prompt` | Function | Creates a new prompt file based on the provided path and content payload. |
| `update_prompt_content` | Function | Overwrites the content of an existing prompt file at the specified path. |
| `delete_prompt` | Function | Deletes a specific prompt file identified by its path. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router utilizes FastAPI's dependency injection system to access application state, specifically the `prompt_manager` and `brain_hub`. Each endpoint performs input validation (e.g., checking for `prompt_manager` existence) before calling corresponding methods on the service layer. Error handling maps specific service exceptions (like `PromptNotFoundError` or `PromptInvalidPathError`) to appropriate HTTP status codes (404, 400, 500).
- **Side Effects:** Interacts with the filesystem implicitly via the `prompt_manager` service when reading, creating, updating, or deleting prompt files.
- **Error Handling:** Catches specific exceptions from the prompt manager (`PromptInvalidPathError`, `PromptNotFoundError`, `PromptAccessError`) and translates them into structured `HTTPException` responses. General exceptions are caught and returned as 500 errors.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`, `fastapi`, `Request`
- **Internal:** [ai/modules/server/routers/auth.py](/ai/modules/server/routers/auth.md), [ai/modules/server/schemas.py](/ai/modules/server/schemas.md), [ai/modules/server/services/prompt_manager.py](/ai/modules/server/services/prompt_manager.md)
