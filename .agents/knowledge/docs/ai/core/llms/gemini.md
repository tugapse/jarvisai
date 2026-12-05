# GeminiAPIModel (`ai/core/llms/gemini.py`)

Handles integration with Google Gemini models using the `google-genai` SDK, supporting both the Gemini Developer API (via API key) and Google Vertex AI (via GCP Application Default Credentials).

## Look here to
- configure or debug Gemini API key authentication or Vertex AI GCP credentials
- adjust how conversation turns, system prompts, tool calls, or images are formatted into `google.genai.types.Content`
- modify generation settings (`temperature`, `top_p`, `top_k`, `max_output_tokens`) sent to Gemini
- inspect how streaming responses and sentinel-based text tool detection execute for Gemini models

## Not here
- Retry policies and API error handling logic: see [api_retry](/ai/core/llms/api_retry.md)
- Base LLM abstract class, token tracking, and streaming event triggers: see [base_llm](/ai/core/llms/base_llm.md)
- Parsing manual tool tags from generated output text: see [tool_registry](/ai/tools/tool_registry.md)

## How it works

### Client Initialization
1. `__init__` sets context window sizes and builds a `RetryPolicy` from supplied parameters.
2. If `use_vertex=True`, `_check_gcp_auth` verifies credentials (checking `GOOGLE_APPLICATION_CREDENTIALS`, default credential paths, or running `gcloud auth print-access-token`). Instantiates `genai.Client(vertexai=True, project=..., location=...)`.
3. If `use_vertex=False`, reads `GEMINI_API_KEY` (or `api_key`) and instantiates a standard `genai.Client`.

### Preparing and Executing Chat Requests
1. `chat` combines system metadata, `self.system_prompt`, and inline system messages into a unified system prompt string passed as `system_instruction` in `types.GenerateContentConfig`.
2. `_convert_messages_to_api` maps message roles: skips `system` roles, maps `tool`/`function` role results to formatted text blocks under `user` role, and formats past tool calls as string representations (`____@tool call:...`). Consecutive turns with the same effective role are merged into a single `types.Content` object.
3. `_append_images_to_history` converts image inputs to PNG byte parts using `PIL.Image` and appends them to the latest `user` message turn.
4. If `stream=True`, `_stream_generator` calls `stream_with_retry` and yields tokens or detected text actions via `handle_sentinel`. If `stream=False`, `_generate_response_sync` calls `call_with_retry` and parses manual tool tags using `ToolRegistry.parse_manual_tags`.

## Changing it

### Adding support for new Gemini configuration options
1. Locate `param_map` in `__init__` to map standard `model_params` keys to API parameter names, or update the options overrides inside `chat`.
2. Pass the new options into `types.GenerateContentConfig` construction inside `chat`.

### Modifying tool payload formatting for Gemini
1. Update `_convert_messages_to_api` to change how assistant tool calls or tool response contents are serialized into `types.Part.from_text`.

## Contracts & pitfalls
- **Role Alternation**: `google-genai` strictly requires alternating roles. `_convert_messages_to_api` merges adjacent messages of the same role to prevent API validation errors.
- **System Prompts**: System messages are not included in the main content list returned by `_convert_messages_to_api`; they must be passed via `types.GenerateContentConfig(system_instruction=...)`.
- **Vertex Auth**: When `use_vertex=True`, missing GCP credentials will raise a `PermissionError` during initialization.
- **Timeout Conversions**: `HttpOptions` expects timeouts in milliseconds; `__init__` converts `retry_policy.timeout` seconds by multiplying by 1000.

## Configuration
- `GEMINI_API_KEY`: API key used for direct Gemini Developer API requests when `use_vertex=False`.
- `GOOGLE_CLOUD_PROJECT`: Default project ID used when `use_vertex=True` if `project_id` is omitted.
- `GOOGLE_APPLICATION_CREDENTIALS`: Path to explicit GCP service account JSON key file checked during `_check_gcp_auth`.
