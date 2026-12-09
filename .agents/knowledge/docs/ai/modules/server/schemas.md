# ChatMessage, ChatCompletionRequest, LoadModelRequest, UpdateSessionRequest, Prompt, PromptData, PromptUpdateRequest, PromptCreateRequest (`src/ai/modules/server/schemas.py`)

This file defines the Pydantic data models used for structuring requests and responses related to chat interactions, model loading, and prompt management within the server API.

## Look here to
- validate the maximum number of images allowed in a user message
- determine the structure needed for a chat completion request payload
- find the schema for updating an existing chat session title or content
- check the constraints on sampling parameters like `temperature` or `top_p` in a request
- see the required structure for loading a specific model via API
- understand the data format for storing and updating prompt files

## Not here
- The actual logic for processing a chat completion request (handled elsewhere).
- The implementation details of how session storage is managed (e.g., file I/O).
- The definition of the AI model itself (e.g., its capabilities or weights).

## How it works
### ChatMessage validation flow
1. A `ChatMessage` instance is created.
2. If `images` are provided, the `@field_validator("images")` runs:
    a. It checks if the list is empty (returns `None` if so).
    b. It verifies `len(images)` does not exceed `MAX_IMAGES_PER_MESSAGE` (4).
    c. It iterates through images, ensuring each matches the `_IMAGE_DATA_URL` regex.
    d. It calculates the byte size of the base64 data and raises an error if it exceeds `MAX_IMAGE_BYTES` (10MB).
3. If validation passes, the list is returned.

### ChatCompletionRequest structure
1. A `ChatCompletionRequest` is instantiated, requiring `messages` (a list of `ChatMessage`).
2. Optional fields like `model`, `system_prompt`, `stream`, and sampling parameters are populated according to their defined types and constraints (e.g., `temperature` must be between 0.0 and 2.0).
3. The `on_busy` field dictates the server's behavior if the requested model is currently in use ("wait", "fail", or "force").

### LoadModelRequest flow
1. A `LoadModelRequest` is created, specifying the target `model` string.
2. The `on_busy` parameter defaults to `"wait"` if not explicitly provided.

### Prompt creation flow
1. A `PromptCreateRequest` is instantiated with a `prompt_path` and initial `content`.
2. This structure is used to initiate the saving of a new prompt file.

## Changing it
### Increasing the maximum number of images per message
1. Modify the constant `MAX_IMAGES_PER_MESSAGE` at the top of the file.
2. Update the corresponding error message within the `_check_images` validator in `ChatMessage`.

### Changing the allowed image formats
1. Modify the regex pattern in `_IMAGE_DATA_URL` to include new image extensions.
2. Update the error message in `_check_images` to reflect the new allowed formats.

## Contracts & pitfalls
- The `ChatMessage` validator assumes that the base64 data length calculation `(len(image) - image.index(",") - 1) * 3 // 4` accurately reflects the original byte size for the limit check.
- `ChatCompletionRequest` sampling parameters (`temperature`, `top_p`, `top_k`, `max_tokens`) override any values set in `model_config_data`.
- The `on_busy` literal in `ChatCompletionRequest` and `LoadModelRequest` must strictly match `"wait"`, `"fail"`, or `"force"`.
- The `images` field in `ChatMessage` is only guaranteed to reach the model if it is the *last* user message.

## Configuration
No configuration.
