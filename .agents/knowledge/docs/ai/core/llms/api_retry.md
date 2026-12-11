# LLMAPIError (`src/ai/core/llms/api_retry.py`)

This file provides shared resilience mechanisms, including automatic retries with exponential backoff, for interacting with remote Large Language Model APIs like Gemini and OpenAI.

## Look here to
- How to implement exponential backoff for LLM API calls?
- What exceptions should be retried for LLM API calls (timeouts, 5xx errors)?
- How to configure retry limits and delays for a specific LLM provider?
- How to handle partial failures during streaming LLM responses?
- Where is the logic to check if an exception is transient?

## Not here
- The specific implementation details of the Gemini or OpenAI SDKs.
- The definition of the LLM provider clients themselves.
- The core logic for generating LLM prompts or responses.

## How it works
### Non-streaming request flow
1. `call_with_retry` starts a loop, incrementing `attempt`.
2. It calls the provided function `fn()`.
3. If `fn()` succeeds, the result is returned.
4. If `fn()` raises an exception `exc`:
    a. It checks if `exc` is non-transient or if `attempt` exceeds `policy.max_retries`. If so, `wrap_error` is called, and the exception is raised.
    b. Otherwise, `policy.delay(attempt, exc)` calculates the wait time (honoring `Retry-After` if present).
    c. `_wait(delay, stop_event)` pauses execution.
    d. The loop continues to the next attempt.

### Streaming request flow
1. `stream_with_retry` starts a loop, incrementing `attempt`.
2. It calls `open_stream()` and iterates over the chunks, yielding each chunk immediately.
3. If the stream completes successfully, the function returns.
4. If an exception `exc` occurs:
    a. If `delivered` is True (chunks were yielded), `wrap_error` is called with `partial=True` and raised.
    b. If `delivered` is False, it checks if `exc` is non-transient or if `attempt` exceeds `policy.max_retries`. If so, `wrap_error` is called, and the exception is raised.
    c. Otherwise, `policy.delay(attempt, exc)` calculates the wait time.
    d. `_wait(delay, stop_event)` pauses execution.
    e. The loop continues to the next attempt.

## Changing it
### Adjusting the definition of transient errors
1. Modify the `TRANSIENT_STATUS` set or `TRANSIENT_CLASS_HINTS` tuple in `src/ai/core/llms/api_retry.py`.
2. If adding new HTTP codes, ensure they are within the 100-600 range for `status_of` to potentially catch them.

### Changing the backoff strategy
1. Modify the default values in the `RetryPolicy` dataclass in `src/ai/core/llms/api_retry.py`.
2. If configuration-driven changes are needed, update the logic within `RetryPolicy.from_config` to read new keys from configuration dictionaries.

## Contracts & pitfalls
- `LLMAPIError` must be used to distinguish API failures from malformed model output.
- `is_transient` relies on inspecting exception attributes (`status_code`, `code`, `http_status`) or class names; changes to SDK exception structures may require updating `TRANSIENT_CLASS_HINTS`.
- `stream_with_retry` guarantees that if an error occurs after the first chunk, it will raise `LLMAPIError(partial=True)`.
- `RetryPolicy.from_config` expects configuration sources to be dictionaries; non-dict sources are skipped.

## Configuration
No configuration.
