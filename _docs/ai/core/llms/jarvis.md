## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| JarvisAiModel | /src/ai/core/llms/jarvis.py |

This component provides a specialized, drop-in client interface for interacting with a custom FastAPI endpoint designated as the JARVIS backend. Its primary responsibility is to abstract the complexities of communicating with this specific external service, ensuring that the interface maintains compatibility with existing Orchestrator and Sentinel protocols.

It functions as a concrete implementation of the `BaseModel` interface, acting as a dedicated LLM service provider within the application architecture. It manages connection parameters, session state, and request routing specifically tailored for the JARVIS custom backend, allowing other parts of the system to treat it as a standard LLM provider while routing traffic to the specialized endpoint.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `JarvisAiModel` | Class | A drop-in client interface tailored for the JARVIS custom FastAPI endpoint. |
| `chat()` | Method | Executes a chat completion request directly to the custom backend endpoint. Accepts messages, optional images, and streaming/options flags. |
| `request_sampling()` | Class Method | Translates request-specific sampling settings (like temperature) into fields consumable by the backend. |
| `clean_cache()` | Method | Forces garbage collection to clear memory buffers. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `chat` method constructs a payload based on the instance's configuration (including `server_model`, `session_id`, etc.). It dynamically injects the system prompt if necessary. It then routes the request either synchronously (`_run_sync_chat`) or asynchronously via streaming (`_run_streaming_chat`), utilizing retry logic defined in `ai/core/llms/api_retry.md`.
- **Side Effects:** Interacts with the network via `httpx` to communicate with the configured `self.endpoint`. It also calls `gc.collect()` in `clean_cache()`.
- **Error Handling:** Catches `httpx.HTTPStatusError` via `_raise_for_status` to capture server-specific details. It wraps network and API errors into `LLMAPIError` (from `ai/core/llms/api_retry.md`) for consistent upstream handling.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_MODEL_NAME` — Specifies the default model name if not provided during initialization.
- `AI_API_BASE_URL` — The base URL for the custom JARVIS API endpoint; defaults to `http://127.0.0.1:9999`.
- `AI_SERVER_MODEL` — Specifies the default model configuration file name the server should load.

**Module Dependencies:**
- **Standard/External:** `httpx`, `json`, `typing`
- **Internal:** [ai/functions.md] (as `func`), [ai/core/llms/api_retry.md] (as `LLMAPIError`, `RetryPolicy`, `call_with_retry`, `stream_with_retry`, `wrap_error`), [ai/core/llms/base_llm.md] (as `BaseModel`)
