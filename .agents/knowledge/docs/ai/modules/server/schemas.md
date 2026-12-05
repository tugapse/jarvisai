# ChatMessage (`src/ai/modules/server/schemas.py`)

This file defines the Pydantic data structures used for serializing and validating chat messages, chat completion requests, and prompt management operations within the server module.

## Look here to
- validate image data URLs and size limits for messages
- define the structure for a request to generate a chat completion
- determine the structure needed to update an existing chat session
- find the schema for loading a specific AI model

## Not here
- The actual logic for processing a chat completion request (handled by other modules).
- The implementation details of how session storage is managed (referenced by `session_folder`).
- The API endpoints themselves (these schemas define the payload for those endpoints).

## How it works
### Validating a ChatMessage
1. A `ChatMessage` is instantiated with `role`, `content`, and optional `images`.
2. The `@field_validator("images")` runs:
    a. If `images` is empty, it returns `None`.
    b. It checks if `len(images)` exceeds `MAX_IMAGES_PER_MESSAGE` (4).
    c. It iterates through images, ensuring each matches the `_IMAGE_DATA_URL` regex pattern.
    d. It calculates image size based on base64 length and checks against `MAX_IMAGE_BYTES` (10MB).
    e. If all checks pass, the list is returned.

### Defining a ChatCompletionRequest
1. A `ChatCompletionRequest` is instantiated, requiring `messages`.
2. Optional fields like `model`, `system_prompt`, `stream`, and sampling parameters (`temperature`, `top_p`, etc.) are set.
3. If `on_busy` is set, it must be one of "wait", "fail", or "force".

### Loading a Model
1. A `LoadModelRequest` is created, specifying the target `model` string.
2. The `on_busy` status is set to "wait" by default if not provided.

### Updating a Session
1. An `UpdateSessionRequest` is created, optionally setting `session_title` or providing `session_content` (which can be a dict or a bare message list).

## Changing it
### Adjusting Image Size Limits
1. Modify `MAX_IMAGE_BYTES` constant at the top of the file.
2. If the validation logic needs to change (e.g., different calculation), modify the `_check_images` method within `ChatMessage`.

### Changing Allowed Model Loading Behavior
1. Modify the default value for `on_busy` in `LoadModelRequest` if the default behavior needs to change from "wait".
2. Update the `Literal` type definition in `LoadModelRequest` if new states are required.

## Contracts & pitfalls
- Image data URLs must strictly match the regex pattern defined by `_IMAGE_DATA_URL`.
- The size calculation for images relies on the assumption that the base64 string length corresponds directly to the byte size after decoding (multiplied by 3/4).
- `ChatCompletionRequest` sampling parameters (`temperature`, `top_p`, etc.) override any values set in `model_config_data`.
- The `on_busy` field in `LoadModelRequest` must only contain values from the defined `Literal` set.

## Configuration
No configuration.
