# OpenAIAPIModel (`src/ai/core/llms/open_ai.py`)

This class implements a generalized interface for interacting with OpenAI-compatible LLM APIs, handling both standard text generation and enforcing a specific Sentinel Protocol for tool interaction.

## Look here to
- How to configure the connection to Azure AI Foundry versus standard OpenAI endpoints.
- Where to modify the logic for flattening tool calls and results into the pure-text Sentinel Protocol.
- How to adjust the token limits or temperature settings for reasoning vs. standard models.
- What happens when the LLM response is intercepted by the Sentinel Protocol during streaming.

## Not here
- The definition of the base LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The specific retry logic implementation: see [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- The definition of available tools: see [ai/tools/tool_registry.md](/ai/tools/tool_registry.md).
- The system-wide logging utilities: see [ai/functions.md](/ai/functions.md).

## How it works
### Initializing the Client
1. The `__init__` method determines the `model_name` (defaulting to 'gpt-4o' or `AI_MODEL_NAME`).
2. It attempts to import `openai` and `AzureOpenAI`; failure raises an `ImportError`.
3. It reads `api_key`, `base_url`, `api_version`, and `azure_endpoint` from arguments or environment variables.
4. It initializes `RetryPolicy` using `RetryPolicy.from_config` and determines `client_timeout` using `httpx`.
5. If `azure_endpoint` is present, it instantiates `self.client` using `AzureOpenAI`; otherwise, it uses `OpenAI`.
6. It checks `model_name` for reasoning keywords to set `self.options` (e.g., `max_completion_tokens` vs. `temperature`).
7. `_load_llm_params` finalizes token tracking metrics based on configuration.

### Synchronous Chat Completion (`chat` with `stream=False`)
1. The `chat` method first checks for a dynamic system prompt within the `messages` list and updates `self.system_prompt` if found.
2. `_convert_messages` transforms the internal message list into the OpenAI schema, flattening tool calls/results into specific text formats (`____@tool call:...` or `[SYSTEM RESULT FOR TOOL...]`).
3. `_request_options` merges model defaults (`self.options`) with request-specific `options`.
4. `call_with_retry` executes the API call.
5. If successful, `_update_token_metrics` logs usage.
6. `ToolRegistry.parse_manual_tags` attempts to extract a tool action from the final text content.
7. If an action is found, it triggers `BaseModel.STREAMING_FINISHED_EVENT` and returns the action dictionary; otherwise, it triggers the event and returns the final text.

### Streaming Chat Completion (`chat` with `stream=True`)
1. `_run_streaming_chat` is called, setting up `sentinel_buffer` and `is_intercepting`.
2. `stream_with_retry` initiates the streaming API call.
3. For each `chunk` received:
    a. `_update_token_metrics` is called if usage data is present.
    b. The content is appended to `full_content`.
    c. `handle_sentinel` processes the content, potentially yielding a tool action or token chunk.
    d. If `handle_sentinel` yields a function call dictionary, the stream is immediately yielded and terminated.
    e. If the stream ends, a termination message is yielded.
4. In the `finally` block, `BaseModel.STREAMING_FINISHED_EVENT` is triggered with the `full_content`.

## Changing it
### Adjusting Token Limits for Reasoning Models
1. Modify the logic within `__init__` inside the `if is_reasoning_model:` block to change the default value for `max_completion_tokens`.
2. If the default needs to change based on a specific configuration key, update the call to `kargs.get('max_new_tokens', 2048)` to reference a different configuration source.
3. Ensure `_load_llm_params` correctly reads the new default if it relies on `kargs`.

### Modifying Sentinel Protocol Text Tags
1. Locate `_convert_messages` and modify the logic for `role == 'assistant'` when `msg.get('tool_calls')` is present. Change the string construction: `text = f"____@tool call:{name}{args_str}"`.
2. Similarly, modify the logic for tool results in `_convert_messages` if the format `[SYSTEM RESULT FOR TOOL '...']` needs alteration.
3. If the parsing logic in `ToolRegistry.parse_manual_tags` needs updating to recognize a new tag format, changes must also be made in [ai/tools/tool_registry.py](/ai/tools/tool_registry.md).

## Contracts & pitfalls
- The class strictly enforces the Sentinel Protocol; native API tool passing is bypassed in `chat` to ensure all tool interactions are flattened into text recognized by `ToolRegistry.parse_manual_tags`.
- The `_convert_messages` function assumes that tool results (`role` in `['tool', 'function']`) are always provided with a `content` field.
- When streaming, the `handle_sentinel` method dictates the flow; if it returns a function call dictionary, the stream is immediately yielded and stopped, bypassing further chunk processing.
- The `chat` method relies on `BaseModel.STREAMING_FINISHED_EVENT` being correctly handled by the caller to finalize state after completion or error.

## Configuration
AI_MODEL_NAME: Controls the default model name, defaults to "gpt-4o".
AI_API_KEY: Controls the API key, defaults to environment variable value.
AI_API_VERSION: Controls the API version, defaults to environment variable value.
AI_AZURE_ENDPOINT: Controls the Azure endpoint URL, defaults to environment variable value.
base_url: Controls the base URL for non-Azure OpenAI connections.
api_version: Controls the API version when connecting to Azure.
timeout, connect_timeout, max_retries, retry_max_wait: These are passed via `**kargs` and are used by `RetryPolicy.from_config` to configure the underlying API calls.
