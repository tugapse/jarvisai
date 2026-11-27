## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| JarvisAiModel | [core/llms/jarvis.py](/core/llms/jarvis.py) |

This component implements `JarvisAiModel`, a specialized client interface designed to interact specifically with a custom FastAPI endpoint designated as the "JARVIS" backend. Its primary responsibility is to abstract the complexities of communicating with this custom service, ensuring that the interface maintains compatibility with existing protocols used by the Orchestrator and Sentinel.

It functions as a service layer component within the application architecture. It encapsulates configuration details—such as `base_url`, `server_model`, and session identifiers—and manages the request lifecycle (sync vs. streaming) when communicating with the external JARVIS backend, leveraging retry mechanisms defined in [ai.core.llms.api_retry.py](/ai/core/llms/api_retry.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisAiModel` | Class | A drop-in client interface tailored for the JARVIS custom FastAPI endpoint. |
| `JarvisAiModel.chat` | Method | Executes a chat completion request to the custom backend. Accepts messages, optional images, and streaming preference. Returns text, dict, or generator. |
| `JarvisAiModel.clean_cache` | Method | Forces garbage collection to clear memory buffers associated with the model instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method dynamically constructs a payload based on instance configuration and input messages. It routes the request either synchronously via `_run_sync_chat` or asynchronously via `_run_streaming_chat`. Image handling involves converting PIL images or file paths into data URLs and attaching them to the last user message via `_attach_images`. The `_raise_for_status` method customizes HTTP error checking to include server-provided detail messages.
- **Side Effects:** Interacts with the network via `httpx` to communicate with the configured `self.endpoint`. It also calls `gc.collect()` in `clean_cache`.
- **Error Handling:** Catches `httpx.HTTPStatusError` (via `_raise_for_status`), `LLMAPIError` (from retry wrappers), and general exceptions during JSON parsing or request execution. It wraps lower-level errors into `LLMAPIError` for consistent upstream handling.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_MODEL_NAME` — Used as the default model name if not provided during initialization.
- `AI_API_BASE_URL` — Used as the default base URL for the custom backend if not provided during initialization.
- `AI_SERVER_MODEL` — Used as the default server model name if not provided during initialization.

**Module Dependencies:**
- **Standard/External:** `os`, `gc`, `json`, `typing`, `httpx`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.core.llms.api_retry.LLMAPIError](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.RetryPolicy](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.call_with_retry](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.stream_with_retry](/ai/core/llms/api_retry.md), [ai.core.llms.api_retry.wrap_error](/ai/core/llms/api_retry.md), [ai.core.llms.base_llm.BaseModel](/ai/core/llms/base_llm.md).