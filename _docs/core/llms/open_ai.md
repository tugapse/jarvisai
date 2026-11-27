## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **OpenAIAPIModel** | [core/llms/open_ai.py](/core/llms/open_ai.py) |

This component provides a generalized, OpenAI-compatible API interface for interacting with various Large Language Models (LLMs). Its primary responsibility is to abstract the underlying provider implementation (OpenAI or Azure AI Foundry) while enforcing a standardized, agnostic protocol for communication within the JARVIS system. It handles initialization, configuration loading, and the translation of internal conversational structures into the required API format.

This class functions as a core service layer within the application architecture. It sits between the high-level reasoning components and the external LLM providers. It relies on [BaseModel](/ai/core/llms/base_llm.md) for inheritance, utilizes [ToolRegistry](/ai/tools/tool_registry.md) for interpreting tool calls, and manages communication reliability via [LLMAPIError](/ai/core/llms/api_retry.md) and [RetryPolicy](/ai/core/llms/api_retry.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OpenAIAPIModel` | Class | A generalized, OpenAI-compatible API interface for JARVIS. |
| `chat` | Method | Executes a chat completion request, supporting both synchronous text/tool action returns and asynchronous streaming. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method first formats the internal message history using `_convert_messages` to enforce a pure-text protocol, flattening tool calls and results into specific text markers (` (`____@tool call:...`). It then uses `_request_options` to apply request-specific overrides to the model's default configuration. Depending on the `stream` flag, it either calls `call_with_retry` for a single response or `stream_with_retry` for chunked output. During streaming, it continuously checks for sentinel tags via `handle_sentinel` to intercept and yield structured tool actions immediately.
- **Side Effects:** Interacts with external APIs (network calls) via the instantiated `self.client`. It mutates internal state related to token tracking via `self.token_info_count` and triggers events via `self.trigger`.
- **Error Handling:** Catches `LLMAPIError` from the retry mechanisms and general `Exception`s, wrapping them using `wrap_error` before logging and re-raising them.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_MODEL_NAME` — Specifies the model name to use; defaults to 'gpt-4o'.
- `AI_API_KEY` — The API key required for authentication; defaults to being read from the environment.
- `AI_API_VERSION` — The specific API version to use for the provider; defaults to environment value or system default.
- `AI_AZURE_ENDPOINT` — The endpoint URL for Azure AI services; used to route to the Azure client.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `gc`, `json`, `typing`, `httpx` (optional).
- **Internal:** [ai.functions](/ai/functions.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md), [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.md), [ai.core.llms.api_retry.LLMAPIError](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.RetryPolicy](/ai/core/llms/api_retry.md), [ai.color.Color](/ai/color.md).