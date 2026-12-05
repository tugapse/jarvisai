# Prompt Router (`src/ai/modules/server/routers/prompts.py`)

This file exposes REST API endpoints for managing, retrieving, and listing saved prompts and model configurations within the server.

## Look here to
- How do I list all saved prompts, optionally filtered by a sub-folder?
- Where is the endpoint to get the content of a specific prompt file by its full path?
- How do I create a new prompt file via API?
- What is the API endpoint for updating the content of an existing prompt?
- Which endpoint lists all known model configurations for the server?
- How do I delete a prompt file using the API?

## Not here
- The definition of prompt data structures: see [ai/modules/server/schemas.md](/ai/modules/server/schemas.md).
- The core logic for reading, writing, or managing prompts: see [ai/modules/server/services/prompt_manager.md](/ai/modules/server/services/prompt_manager.md).
- Authentication requirements for modification endpoints: see [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).

## How it works
### Listing Prompts
1. Request hits `get_prompts` endpoint.
2. Retrieves `prompt_manager` from `request.app.state`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.list_prompts(prompt_folder)`.
5. Catches `PromptInvalidPathError` to return HTTP 400, or general exceptions to return HTTP 500.
6. Returns the list wrapped in `{"prompts": [...]}`.

### Reading Prompt Content
1. Request hits `get_prompt_content` endpoint with `prompt_path`.
2. Retrieves `prompt_manager` from `request.app.state`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.read_prompt(prompt_path)`.
5. Catches `PromptNotFoundError` to return HTTP 404, `PromptInvalidPathError` to return HTTP 400, or general exceptions to return HTTP 500.

### Listing Model Configurations
1. Request hits `get_model_configs` endpoint.
2. Retrieves `brain_hub` from `request.app.state`.
3. If `brain_hub` is None, raises HTTP 500.
4. Calls `brain_hub.list_model_configs(folder)` and returns the result directly.

### Creating a Prompt
1. Request hits `create_prompt` endpoint, requiring device authentication via `require_device`.
2. Retrieves `prompt_manager` from `request.app.state`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.create_prompt(payload.prompt_path, payload.content)`.
5. Handles `PromptInvalidPathError` (HTTP 400), `PromptAccessError` (HTTP 500), or general exceptions (HTTP 500).

### Updating Prompt Content
1. Request hits `update_prompt_content` endpoint, requiring device authentication via `require_device`.
2. Retrieves `prompt_manager` from `request.app.state`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.update_prompt(prompt_path, payload.content)`.
5. Handles `PromptNotFoundError` (HTTP 404), `PromptInvalidPathError` (HTTP 400), `PromptAccessError` (HTTP 500), or general exceptions (HTTP 500).

### Deleting a Prompt
1. Request hits `delete_prompt` endpoint, requiring device authentication via `require_device`.
2. Retrieves `prompt_manager` from `request.app.state`.
3. If `prompt_manager` is None, raises HTTP 500.
4. Calls `prompt_manager.delete_prompt(prompt_path)`.
5. Handles `PromptNotFoundError` (HTTP 404), `PromptInvalidPathError` (HTTP 400), `PromptAccessError` (HTTP 500), or general exceptions (HTTP 500).

## Changing it
### Modifying Prompt Listing Behavior
1. Modify the logic inside `get_prompts` to change how `prompt_folder` is interpreted or used.
2. Ensure the `prompt_manager` instance retrieved from `request.app.state` is correctly configured for the new behavior.
3. Verify that the exception handling correctly maps new errors from `prompt_manager.list_prompts` to appropriate HTTP codes.

### Changing Prompt Creation Validation
1. Modify `create_prompt` to accept a new validation parameter from `PromptCreateRequest`.
2. Update the call to `prompt_manager.create_prompt` to pass the new parameter.
3. If the new validation logic is complex, consider updating the error handling to catch a specific new exception type from `prompt_manager.py`.

## Contracts & pitfalls
- The `prompt_manager` object *must* be present and correctly initialized in `request.app.state` for all endpoints to function, otherwise HTTP 500 is returned.
- Path parameters (`prompt_path`) are expected to be valid file paths as interpreted by the underlying `prompt_manager`.
- Modification endpoints (`create_prompt`, `update_prompt_content`, `delete_prompt`) require successful authentication via `require_device`.
- The `get_model_configs` endpoint relies on the existence of a `brain_hub` attribute on `request.app.state`.

## Configuration
No configuration.
