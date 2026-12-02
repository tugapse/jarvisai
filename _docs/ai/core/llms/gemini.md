## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| GeminiAPIModel | /src/ai/core/llms/gemini.py |

This component provides a concrete implementation of the `BaseModel` interface specifically for interacting with Google's Gemini API. Its primary responsibility is to manage the connection, configuration, and execution of text and multimodal generation requests against Gemini models, supporting both direct API key usage and Google Vertex AI integration.

This class serves as a specialized service layer within the application's LLM infrastructure. It inherits from [BaseModel](/ai/core/llms/base_llm.md) and utilizes utilities from [ai/functions.md] for logging and [ai/core/llms/api_retry.md] for robust request handling. It integrates with [ai/tools/tool_registry.md] to process tool calls returned by the model.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `GeminiAPIModel` | Class | Implements the Gemini API model interface, supporting both direct API key usage and Google Vertex AI integration. |
| `chat` | Method | Executes the chat/generation request. Accepts a list of messages, optional images, and configuration options. Returns a generator if streaming is enabled, or the final response text/action otherwise. |
| `load_images` | Method | Loads a list of image inputs (either file paths or PIL Image objects) and converts them into the format required by the GenAI API. |
| `is_gpu_available` | Method | Checks the local environment to determine if a GPU is available for computation. |
| `clean_cache` | Method | Triggers a garbage collection cycle to free up memory. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method first constructs a dynamic system prompt by combining the instance's system prompt with any system messages provided in the input. It then converts the internal message structure into the specific `types.Content` format required by the Google GenAI API via `_convert_messages_to_api`. Depending on the `stream` flag, it either calls `_stream_generator` (which wraps the API call with retry logic) or `_generate_response_sync` (which calls the API synchronously). The streaming generator handles sentinel detection to yield function call actions or tokens as they arrive.
- **Side Effects:** Interacts with the network via the `google.genai` client for API calls. Reads environment variables (`GEMINI_API_KEY`, `GOOGLE_CLOUD_PROJECT`) and checks the filesystem for GCP credentials via `_check_gcp_auth`. It also spawns a subprocess (`gcloud`) during authentication checks.
- **Error Handling:** Catches `LLMAPIError` during streaming to log the error via [ai/functions.md] and re-raises it. General exceptions during streaming are wrapped using `wrap_error` from [ai/core/llms/api_retry.md] and re-raised.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `GEMINI_API_KEY` — The API key required when using direct Gemini mode (non-Vertex AI).
- `GOOGLE_CLOUD_PROJECT` — The Google Cloud Project ID used when initializing the Vertex AI client.
- `GOOGLE_APPLICATION_CREDENTIALS` — Path to the service account credentials file used for ADC authentication.

**Module Dependencies:**
- **Standard/External:** `os`, `io`, `gc`, `subprocess`, `warnings`, `json`, `google.genai`, `google.genai.types`, `PIL.Image` (imported conditionally).
- **Internal:** [ai/functions.md], [ai/core/llms/base_llm.md], [ai/core/llms/api_retry.md], [ai/color.md], [ai/tools/tool_registry.md].
