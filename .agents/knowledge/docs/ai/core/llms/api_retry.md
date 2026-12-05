# LLMAPIError and Retry Logic (`src/ai/core/llms/api_retry.py`)

This file provides shared resilience helpers for interacting with remote LLM APIs, implementing exponential backoff and distinguishing between transient and permanent API failures.

## Look here to
- How to implement exponential backoff for LLM API calls.
- What conditions trigger a retry for a remote LLM API call.
- How to handle partial failures during streaming LLM responses.
- How to configure retry behavior using `RetryPolicy`.
- How to check if an arbitrary exception is transient for LLM API purposes.

## Not here
- The specific implementation details of the LLM providers (e.g., Gemini or OpenAI).
- The definition of the `LLMAPIError` itself; its structure is defined here, but its usage context is elsewhere.
- The logic for determining if an error is permanent vs. transient, which relies on inspecting exception attributes.

## How it works
### Non-streaming request flow
1. `call_with_retry` starts a loop, incrementing `attempt`.
2. It executes the provided function `fn()`.
3. If an exception occurs, it checks if `is_transient(exc)` is false or if `attempt > policy.max_retries`. If so, it raises `wrap_error`.
4. If transient and retries remain, it calculates `delay` using `policy.delay(attempt, exc)`, logs a warning, and calls `_wait`.
5. The loop continues until success or max retries are hit.

### Streaming request flow
1. `stream_with_retry` starts a loop, incrementing `attempt`.
2. It calls `open_stream()` and iterates over chunks, yielding each chunk immediately.
3. If the stream completes successfully, the function returns.
4. If an exception occurs:
    a. If `delivered` is true (chunks were yielded), it raises `wrap_error` with `partial=True`.
    b. If not delivered, it checks for transient status and retry limits, similar to the non-streaming flow, calculating delay via `policy.delay`.
    c. If interrupted by `stop_event`, it raises `wrap_error`.

## Changing it
### Adjusting default retry behavior
1. Modify the default values in the `RetryPolicy` dataclass (e.g., `max_retries`, `base_delay`).
2. If the default backoff logic needs modification, adjust the calculation within `RetryPolicy.delay`.

### Changing transient error detection
1. Update the `TRANSIENT_STATUS` set or `TRANSIENT_CLASS_HINTS` tuple in `src/ai/core/llms/api_retry.py`.
2. If a new exception type needs to be recognized as transient, update `is_transient`.

### Modifying how configuration maps to policy
1. Update the key/attribute mappings within `RetryPolicy.from_config` if a new configuration source or setting is introduced.

## Contracts & pitfalls
- `LLMAPIError` must be used by callers to distinguish API failures from application logic errors.
- `is_transient` relies on inspecting exception attributes (`status_code`, `code`, `http_status`) or class names; changes in provider SDKs might break this inspection.
- In `stream_with_retry`, a failure after the first chunk is *always* marked as partial, meaning the caller must handle the incomplete result.
- `RetryPolicy.from_config` assumes that configuration sources are dictionaries; non-dictionary inputs are skipped.

## Configuration
No configuration.
