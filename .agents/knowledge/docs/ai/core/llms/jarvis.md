# JarvisAiModel (`src/ai/core/llms/jarvis.py`)

This file implements `JarvisAiModel`, a client interface specifically designed to communicate with a custom FastAPI backend endpoint for LLM interactions.

## Look here to
- How do I configure the `base_url` or `server_model` for the Jarvis backend connection?
- Where is the logic for falling back to a local model when the remote server is unreachable?
- How can I modify the request payload sent to the backend, such as adding custom sampling parameters?
- What controls the timeout and retry policy for remote API calls?
- How is the system prompt dynamically injected or overridden during a chat request?

## Not here
- The definition of the base LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The implementation details of retry logic: see [ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md).
- The process state management: see [ai/services/process_manager.md](/ai/services/process_manager.md).

## How it works
### Initializing the connection
1. `JarvisAiModel.__init__` reads configuration from `kargs` or environment variables (`AI_MODEL_NAME`, `AI_API_BASE_URL`, `AI_SERVER_MODEL`) to set `base_url`, `server_model`, and `on_busy`.
2. It initializes `RetryPolicy` using `call_with_retry` configuration derived from `kargs` and `time_out`.
3. If `fallback_model` is provided in `kargs`, it instantiates `RelayFallback` using `ai/config.py` and sets `self.fallback`.

### Synchronous Chat Request
1. `JarvisAiModel._run_sync_chat` constructs the payload using `self.request_sampling(options)` and `self.client_info()`.
2. It calls `call_with_retry` on the request function, which uses `httpx.Client` configured with `self._timeout()`.
3. Upon success, it extracts content and triggers the `token` event; upon failure, it raises `LLMAPIError`.

### Streaming Chat Request
1. `JarvisAiModel.chat` checks for `self.fallback`. If present and `fallback.relay_down()` is true, it calls `_chat_locally`.
2. If no fallback or the server is up, it calls `_stream_with_fallback`.
3. `_stream_with_fallback` calls `_chat_remote` (which uses `stream_with_retry` and `_open_stream`).
4. `_open_stream` uses `httpx.stream` to iterate over SSE lines, yielding content chunks until `[DONE]` is received or `self.stop_generation_event` is set.
5. `_run_streaming_chat` wraps this, managing the `_waiting` state via `_set_waiting` before and after the stream.

### Local Fallback Execution
1. `JarvisAiModel.chat` calls `_chat_locally` if the remote server is down.
2. `_chat_locally` attempts to load the local model via `fallback.local_model()`.
3. It calls `_fit_local_context` to trim the input messages to fit the local model's context window.
4. It notifies the fallback mechanism via `notify_fallback` before calling `local.chat`.

## Changing it
### Adjusting Remote API Endpoint or Model Name
1. Modify the `base_url` or `server_model` passed during `JarvisAiModel` instantiation, either via `kargs` or by setting `AI_API_BASE_URL` / `AI_SERVER_MODEL` environment variables.
2. If changing the endpoint structure, update `self.endpoint` calculation in `__init__`.

### Implementing a Custom Fallback Mechanism
1. Modify `JarvisAiModel.chat` to change the condition under which `_chat_locally` is called (e.g., changing the check on `fallback.relay_down()`).
2. If the local model loading fails in `_chat_locally`, adjust the error message construction or the exception raised.

### Modifying Context Fitting Logic for Local Fallback
1. Change the logic within `JarvisAiModel._fit_local_context` to alter how `reserve` tokens are calculated or how `fit_messages` is called.
2. If the token estimation method needs changing, update the call to `ai/modules/server/relay_fallback.py` functions (`estimate_tokens`, `fit_messages`).

## Contracts & pitfalls
- The `self.server_model` must correspond to a model configuration file known to the backend server for successful remote calls.
- When using local fallback, the local model must support vision if `images` are provided, otherwise `LLMAPIError` is raised in `_chat_locally`.
- The `_waiting` state must be correctly managed by `_set_waiting` in `_run_streaming_chat` to accurately reflect server load via `ProcessManager.set_state`.
- `_raise_for_status` relies on the backend returning a JSON body containing a `"detail"` key for non-2xx errors to provide useful context.

## Configuration
AI_MODEL_NAME: Controls the default model name if not provided during initialization. Default: "default".
AI_API_BASE_URL: Controls the base URL for the custom FastAPI endpoint. Default: "http://127.0.0.1:9999".
AI_SERVER_MODEL: Controls the default server model name if not provided during initialization. Default: `model_name`.
