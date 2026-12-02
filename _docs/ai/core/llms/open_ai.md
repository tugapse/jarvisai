## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| OpenAIAPIModel | /src/ai/core/llms/open_ai.py |

This component provides a generalized, OpenAI-compatible API interface for managing interactions with various Large Language Models (LLMs) that adhere to the OpenAI specification. Its primary responsibility is to abstract the underlying API calls—whether to OpenAI or Azure AI Foundry—into a unified interface, handling text generation, streaming, and specialized tool call interception.

This class serves as a core service layer within the application architecture. It inherits from [BaseModel](/ai/core/llms/base_llm.md) and utilizes utilities from [ToolRegistry](/ai/tools/tool_registry.md) to enforce the Sentinel Protocol, ensuring that tool interactions are processed agnostic of the specific LLM provider being used.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OpenAIAPIModel` | Class | Handles initialization, configuration, and execution of LLM requests compatible with OpenAI standards. |
| `chat` | Method | Executes a chat completion request, returning text, a tool action dictionary, or a generator for streaming responses. |
| `clean_cache` | Method | Forces garbage collection to clear memory buffers associated with the model instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes by detecting whether to use the standard `openai.OpenAI` or `azure.AzureOpenAI` client based on configuration. It then formats internal conversation messages into the required OpenAI schema, flattening tool calls and results into pure text to enforce protocol consistency. The `chat` method manages synchronous vs. streaming execution, while `_run_streaming_chat` handles chunk-by-chunk processing and Sentinel interception.
- **Side Effects:** Interacts with external APIs (OpenAI/Azure) via HTTP requests. It reads configuration from environment variables and mutates internal state (token metrics, system prompt).
- **Error Handling:** Catches `LLMAPIError` from the API layer and general `Exception`s, wrapping them with context using `wrap_error` before triggering internal events and re-raising.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_MODEL_NAME` — Specifies the model name to use; defaults to "gpt-4o".
- `AI_API_KEY` — The API key required for authentication; defaults to null if not provided.
- `AI_API_VERSION` — Specifies the API version to use for Azure endpoints; defaults to null if not provided.
- `AI_AZURE_ENDPOINT` — The base URL for the Azure AI service endpoint; defaults to null if not provided.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `gc`, `json`, `typing`, `httpx`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/tools/tool_registry.md](/ai/tools/tool_registry.md), [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md), [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md), [ai/color.md](/ai/color.md)
