# OpenAIAPIModel (`ai/core/llms/open_ai.py`)

Provides a unified interface for OpenAI and OpenAI-compatible API providers (OpenAI, Azure AI Foundry, Mistral, Ollama, vLLM). It flattens incoming messages into pure text and intercepts output streams to enforce the Sentinel tool calling protocol.

## Look here to
- change how Azure OpenAI endpoints or standard OpenAI-compatible API clients are initialized
- adjust default sampling parameters or reasoning model (`o1`, `nano`) parameter mapping
- modify pure-text flattening of tool calls and tool results sent to OpenAI-compatible endpoints
- update token usage telemetry processing from completion API responses

## Not here
- Retry policies and API call retries: managed in [api_retry.py](/ai/core/llms/api_retry.md).
- Base LLM attributes and generic Sentinel interception logic: defined in [base_llm.py](/ai/core/llms/base_llm.md).
- Manual tag parsing for text-based tool calls: handled by [tool_registry.py](/ai/tools/tool_registry.md).

## How it works
### Executing chat completions
1. Client instantiation configures either `AzureOpenAI` (if `azure_endpoint` is provided) or standard `OpenAI`, explicitly disabling internal SDK retries (`max_retries=0`).
2. `chat` extracts dynamic system prompts, flattens message history into pure text using `_convert_messages`, and constructs model options via `_request_options`.
3. For non-streaming requests (`stream=False`), `chat` calls `call_with_retry`, updates token metrics via `_update_token_metrics`, parses any text actions using `ToolRegistry.parse_manual_tags`, and returns the action or text.
4. For streaming requests (`stream=True`), `_run_streaming_chat` delegates execution to `stream_with_retry`, tracks token usage from response chunks, passes content through `handle_sentinel`, and yields text tokens or detected tool action dictionaries.

## Changing it
### Supporting a new OpenAI-compatible option
1. Update `__init__` or `_request_options` to parse the keyword argument into `self.options`.
2. Adjust `_request_options` to ensure parameters specific to reasoning models vs standard models are correctly handled.

## Contracts & pitfalls
- Client SDK retries are disabled (`max_retries=0`) during client setup so retries rely exclusively on [api_retry.py](/ai/core/llms/api_retry.md).
- Native API function calling is deliberately bypassed; tool messages and calls are converted into `____@tool` text directives to enforce the protocol.
- Models containing keywords `o1-`, `o1`, `nano`, or `reasoning` in their names set `max_completion_tokens` and omit `temperature` and `top_p` sampling arguments.
- Image inputs are unsupported (`supports_vision` defaults to `False` in [base_llm.py](/ai/core/llms/base_llm.md)).

## Configuration
- `AI_MODEL_NAME`: Target model or deployment ID when unassigned (default: `gpt-4o`).
- `AI_API_KEY`: API key for OpenAI or Azure provider authentication.
- `AI_API_VERSION`: API version header for Azure OpenAI connections (default: `2024-05-01-preview`).
- `AI_AZURE_ENDPOINT`: Base Azure endpoint URL; setting this routes requests to the Azure client.
