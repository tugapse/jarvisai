# JarvisAiModel (`src/ai/core/llms/jarvis.py`)

This file implements the `JarvisAiModel` class, which serves as a drop-in client interface specifically tailored to communicate with a custom FastAPI backend endpoint for LLM interactions.

## Look here to
- How to configure the `base_url` or `AI_API_BASE_URL` for the custom backend.
- Where to modify the `server_model` name used when calling the backend.
- How to inject or override the `system_prompt` dynamically during a `chat` call.
- How to pass custom sampling parameters like `temperature` or `top_p` for a specific request.
- Where to find the logic for handling image attachments in the `chat` method.

## Not here
- The definition of the base LLM interface: `ai/core/llms/base_llm.md`.
- The implementation of retry logic: `ai/core/llms/api_retry.md`.
- General logging utilities: `ai/functions.md`.

## How it works
### Initializing the Interface
1. The `JarvisAiModel` is initialized, reading `model_name` from `AI_MODEL_NAME` or defaulting to "default".
2. `base_url` is set from `AI_API_BASE_URL` or defaulting to "http://127.0.0.1:9999".
3. `server_model` is determined by checking `AI_SERVER_MODEL` or falling back to `model_name`.
4. `retry_policy` is established using `RetryPolicy.from_config` based on the provided `timeout`.

### Synchronous Chat Flow
1. The `chat` method first checks for and injects a system prompt if one is provided in the message list.
2. If images are present, `_attach_images` modifies the message list by converting images to data URLs and attaching them to the last user message.
3. A payload is constructed, including `server_model`, `session_id`, and any request-specific sampling options derived from `request_sampling`.
4. If `stream` is False, `_run_sync_chat` executes a POST request using `call_with_retry` and returns the final text content.

### Streaming Chat Flow
1. The `chat` method calls `_run_streaming_chat` if `stream` is True.
2. `_run_streaming_chat` uses `stream_with_retry` to repeatedly call `_open_stream`.
3. `_open_stream` establishes a streaming POST connection, iterates over SSE lines, parses JSON chunks, and yields the content chunk if it is not `[DONE]`.
4. During streaming, `self.trigger("token", content)` is called for each chunk.

## Changing it
### Modifying the Backend Endpoint URL
1. Change the default URL in `__init__` from `"http://127.0.0.1:9999"` to the desired address.
2. Alternatively, ensure the `AI_API_BASE_URL` environment variable is set correctly before initialization.

### Changing Image Handling Limits
1. Modify the `MAX_IMAGES` class attribute to change the maximum number of images accepted by the server.
2. If the server's limit changes, ensure the corresponding documentation in the backend is updated.

## Contracts & pitfalls
- The `chat` method assumes that if `stream` is True, the response must be handled as a generator, and if False, it must be a string or dictionary.
- `_raise_for_status` relies on the backend returning a JSON body containing a `"detail"` key for non-2xx errors to provide useful context.
- The `request_sampling` method strictly ignores any keys listed in `_CONFIG_ONLY_KEYS` when constructing the request payload.
- The `_attach_images` method raises `ValueError` if no user message exists to attach images to.

## Configuration
AI_MODEL_NAME: Controls the default model name if none is provided during initialization. Default: "default".
AI_API_BASE_URL: Controls the base URL for the custom backend endpoint. Default: "http://127.0.0.1:9999".
AI_SERVER_MODEL: Controls the default model configuration file name loaded by the server. Default: None (uses `model_name`).
