# Prompts Router (`src/ai/modules/server/routers/prompts.py`)

This file exposes RESTful API endpoints for managing and retrieving saved prompts and listing available model configurations on the server.

## Look here to
- How do I list all saved prompts, optionally filtering by a sub-folder?
- Where is the endpoint to retrieve the content of a specific prompt file by its full path?
- How can I create a new prompt using the API?
- What is the flow for updating an existing prompt's content?
- Which endpoint lists all known model configurations available to the server?
- How is prompt deletion handled, specifically when a prompt reverts to a system default?

## Not here
- The definition of `PromptCreateRequest` or `PromptUpdateRequest`: see [ai/modules/server/schemas.md](/ai/modules/server/schemas.md).
- The core logic for reading/writing prompts: see [ai/modules/server/services/prompt_manager.md](/ai/modules/server/services/prompt_manager.md).
- Authentication requirements for modification endpoints: see [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).

## How it works
### Retrieving all prompts
1. `get_prompts` is called, accessing `request.app.state.prompt_manager`.
2. If `prompt_manager` is None, raises HTTP 500.
3. Calls `prompt_manager.list_prompts(prompt_folder)`.
4. Returns the list wrapped in `{"prompts": [...]}` or raises HTTP 400/500 on manager exceptions.

### Retrieving a specific prompt content
1. `get_prompt_content` is called, accessing `request.app.state.prompt_manager`.
2. If `prompt_manager` is None, raises HTTP 500.
3. Calls `prompt_manager.read_prompt(prompt_path)`.
4. Returns the content or raises HTTP 404/400/500 on manager exceptions.

### Listing model configurations
1. `get_model_configs` accesses `request.app.state.brain_hub`.
2. If `brain_hub` is None, raises HTTP 500.
3. Calls `brain_hub.list_model_configs(folder)` and returns the result directly.

### Creating a prompt
1. `create_prompt` is called, requiring `require_device` dependency.
2. Accesses `request.app.state.prompt_manager`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.create_prompt(payload.prompt_path, payload.content)`.
5. Returns the result or raises HTTP 400/500 based on `PromptInvalidPathError`/`PromptAccessError`.

### Updating prompt content
1. `update_prompt_content` is called, requiring `require_device` dependency.
2. Accesses `request.app.state.prompt_manager`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.update_prompt(prompt_path, payload.content)`.
5. Returns the result or raises HTTP 404/400/500 based on manager exceptions.

### Deleting a prompt
1. `delete_prompt` is called, requiring `require_device` dependency.
2. Accesses `request.app.state.prompt_manager`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.delete_prompt(prompt_path)`.
5. Returns success message or raises HTTP 409 (conflict), 404, 400, or 500.

## Changing it
### Modifying prompt listing behavior
1. Modify the logic within `get_prompts` to handle different filtering criteria if `prompt_folder` is present.
2. Ensure the `prompt_manager.list_prompts` call correctly reflects the new filtering logic.
3. Verify that `PromptInvalidPathError` correctly maps to HTTP 400.

### Changing prompt creation validation
1. Adjust the validation logic within `create_prompt` to accept new constraints on `payload.prompt_path`.
2. Update the exception handling to catch new specific errors from `prompt_manager.create_prompt`.
3. Ensure the dependency `require_device` is still appropriate for the new creation flow.

## Contracts & pitfalls
- All endpoints rely on `request.app.state.prompt_manager` being correctly initialized; failure results in HTTP 500.
- `update_prompt_content` explicitly states that updates are always written to the user folder, overriding system defaults, which are rewritten on startup.
- Deleting a prompt can result in a 409 Conflict if the prompt only exists as a system default.
- Path parameters (`prompt_path`) are used for both reading/updating/deleting and must be validated by the underlying `prompt_manager`.

## Configuration
No configuration.
