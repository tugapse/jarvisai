## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GeminiAPIModel | /core/llms/gemini.py |

This component implements the `GeminiAPIModel` class, serving as the primary interface for interacting with Google's Gemini models via both the standard Gemini API and Google Vertex AI. Its core responsibility is to abstract the complexities of API communication, handling configuration, message serialization, and execution of generation and chat requests.

This class functions as a specialized service layer within the application's LLM infrastructure. It inherits from [BaseModel](/ai/core/llms/base_llm.md) and relies on [RetryPolicy](/ai/core/llms/api_retry.md) for robust network operations. It integrates with [ToolRegistry](/ai/tools/tool_registry.md) for function calling and uses [Color](/ai/color.md) for logging diagnostics.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `GeminiAPIModel` | Class | Implements the Gemini API model interface, supporting both direct API key usage and Google Vertex AI integration. |
| `chat` | Method | Executes a chat session against the Gemini model, handling message conversion, system prompt injection, and streaming/synchronous response generation. |
| `load_images` | Method | Processes a list of image inputs (paths or objects), converting them into `types.Part` objects suitable for the Gemini API. |
| `clean_cache` | Method | Triggers a garbage collection cycle to clean up memory associated with the model instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `GeminiAPIModel` initializes either a direct API client (using `GEMINI_API_KEY` or `api_key`) or a Vertex AI client (requiring GCP authentication). The `_convert_messages_to_api` method transforms the internal message structure into the format required by the Google GenAI API, handling roles, tool calls, and content aggregation. The `chat` method manages the flow, injecting system prompts and executing either a streaming or synchronous call via `stream_with_retry` or `call_with_retry`.
- **Side Effects:** Interacts with the network via `google.genai.Client` for API calls. It reads environment variables (`os.environ.get`) and potentially spawns external processes (`subprocess.run`) during GCP authentication checks. It mutates internal state related to generation events (`self.stop_generation_event`).
- **Error Handling:** Catches `LLMAPIError` during streaming, re-raising it after logging. It also catches general exceptions during streaming, wrapping them into a typed error using `wrap_error` before re-raising. It raises `PermissionError` if Vertex AI is selected but authentication fails.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `GEMINI_API_KEY` — The API key required when using the direct Gemini Developer API mode.
- `GOOGLE_CLOUD_PROJECT` — The GCP project ID used when initializing the Vertex AI client.

**Module Dependencies:**
- **Standard/External:** `os`, `io`, `gc`, `subprocess`, `warnings`, `json`, `google.genai`, `google.genai.types`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.md), [ai.core.llms.api_retry.LLMAPIError](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.RetryPolicy](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.call_with_retry](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.stream_with_retry](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.wrap_error](/ai/core/llms/api_retry.md), [ai.color.Color](/ai/color.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md).