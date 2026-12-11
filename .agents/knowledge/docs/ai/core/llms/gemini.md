# GeminiAPIModel (`src/ai/core/llms/gemini.py`)

This file implements the interface for interacting with Google's Gemini models, supporting both direct API key usage and Google Vertex AI integration for chat and generation requests.

## Look here to
- How do I configure `GeminiAPIModel` to use Google Vertex AI instead of a direct API key?
- Where is the logic for converting internal message formats into the Google GenAI API structure?
- How can I modify the parameters passed to the Gemini API call, such as `temperature` or `max_output_tokens`?
- What is the flow for handling streamed responses, including sentinel detection?
- How is the system prompt combined with user messages before being sent to Gemini?

## Not here
- The definition of the base model interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The specific retry logic implementation: see [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- The definition of the `ToolRegistry` parsing logic: see [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).

## How it works
### Initializing GeminiAPIModel
1. `GeminiAPIModel.__init__` is called, setting up `self.use_vertex` and resolving the API key or `project_id`.
2. If `self.use_vertex` is true, `_check_gcp_auth` is called; if it fails, a `PermissionError` is raised. A `genai.Client` is initialized with `vertexai=True`.
3. If `self.use_vertex` is false, the `GEMINI_API_KEY` environment variable or provided `api_key` is used to initialize the `genai.Client`.
4. `self.config_kwargs` are populated by mapping user-friendly parameters (`temperature`, `max_new_tokens`) to API-specific ones (`temperature`, `max_output_tokens`).

### Chat Generation (Synchronous)
1. `chat` is called, which first constructs `dynamic_system_prompt` by combining `self.system_prompt` and any 'system' messages from the input `messages`.
2. `_convert_messages_to_api` transforms the input `messages` into `types.Content` objects, handling role mapping and special formatting for tool calls.
3. `config` is created using `types.GenerateContentConfig` incorporating `dynamic_system_prompt` as `system_instruction`.
4. `_generate_response_sync` calls `call_with_retry` to execute `self.client.models.generate_content`, and returns the resulting text or a parsed action from `ToolRegistry.parse_manual_tags`.

### Chat Generation (Streaming)
1. `chat` is called, and if `stream=True`, `_stream_generator` is executed.
2. `_stream_generator` calls `stream_with_retry` to get a response stream from `self.client.models.generate_content_stream`.
3. For each `chunk`, the code checks for `finish_reason` and `block_reason`.
4. The content is processed by `handle_sentinel`, which checks for sentinel tags.
5. If a function call sentinel is detected, `self.trigger("tool_detected", ...)` is called, and the function call is yielded immediately.
6. Otherwise, the token is yielded, and `self.trigger("token", ...)` is called.
7. Upon completion or interruption, `self.trigger(BaseModel.STREAMING_FINISHED_EVENT, full_content)` is called.

## Changing it
### Adjusting API Call Parameters
1. Modify the `param_map` list within `__init__` to map new internal parameters to existing or new API parameters.
2. Ensure the corresponding logic in `chat` correctly merges these new parameters into `current_options` if they are passed in the `options` dictionary.

### Modifying Message Conversion Logic
1. Edit `_convert_messages_to_api` to change how specific roles (e.g., 'tool', 'function') are represented in the API payload.
2. If changing how tool calls are represented, ensure the corresponding parsing logic in [ai/tools/tool_registry.py](/ai/tools/tool_registry.md) is updated to match the new format.

## Contracts & pitfalls
- The `_convert_messages_to_api` function assumes that if a message has `tool_calls`, the arguments are either a dictionary or can be serialized via `json.dumps`.
- The `chat` method relies on `self.system_prompt` *never* being discarded, even if the input messages contain a 'system' role.
- Streaming relies on the presence of sentinel tags (`____@tool call:...`) within the streamed text to trigger tool detection.
- The `_check_gcp_auth` method has specific fallback paths for credential discovery; failure to find credentials results in a `PermissionError`.

## Configuration
No configuration.
