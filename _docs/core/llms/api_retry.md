## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **api_retry** | [core/llms/api_retry.py](/core/llms/api_retry.py) |

This component provides shared resilience helpers designed to manage transient failures when interacting with external Large Language Model (LLM) APIs, such as Gemini or OpenAI-compatible services. Its primary responsibility is to automatically retry requests that fail due to temporary network issues, rate limits, or server overload, using exponential backoff to prevent overwhelming the external service. It distinguishes between transient errors (which warrant a retry) and permanent errors (which fail fast).

This module functions as a core utility layer within the service architecture, sitting between the main LLM interaction logic and the external provider SDKs. It encapsulates the retry logic, error classification (`is_transient`), and policy management (`RetryPolicy`), allowing higher-level components to call LLM functions with guaranteed resilience without needing to implement complex retry loops themselves.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LLMAPIError` | Class | Represents a failure during an LLM API call that is not due to the model's output. Stores details like provider, transient status, and attempt count. |
| `status_of` | Function | Attempts to extract a best-effort HTTP status code from an arbitrary SDK exception. |
| `is_transient` | Function | Determines if a given exception is considered transient (retryable) based on HTTP status codes, exception types, or internal hints. |
| `retry_after_seconds` | Function | Checks an exception's response headers for a `Retry-After` value, honoring server-suggested wait times. |
| `RetryPolicy` | Class | Defines the parameters for the retry mechanism, including maximum retries, base delay, and timeouts. |
| `RetryPolicy.from_config` | Class Method | Instantiates a `RetryPolicy` by parsing configuration dictionaries from various sources. |
| `RetryPolicy.delay` | Method | Calculates the appropriate backoff delay for a given retry attempt, incorporating jitter and `Retry-After` headers. |
| `wrap_error` | Function | Wraps an incoming exception into an `LLMAPIError`, standardizing the error format and updating attempt counts. |
| `_wait` | Function | Pauses execution for a specified duration, respecting an optional stop event for graceful interruption. |
| `call_with_retry` | Function | Executes a synchronous function (`fn`) repeatedly, applying the `RetryPolicy` upon transient failure. |
| `stream_with_retry` | Function | Executes a streaming function (`open_stream`) repeatedly, handling transient errors before the first chunk, but raising a partial error if failure occurs mid-stream. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system relies on `is_transient` to classify errors. `call_with_retry` uses a `while True` loop, incrementing an attempt counter, and calls `policy.delay` to determine the wait time before re-executing the provided function `fn`. `stream_with_retry` uses a generator pattern, yielding chunks while wrapping the entire stream execution in a retry loop, specifically checking the `delivered` flag to differentiate between pre-chunk and post-chunk failures.
- **Side Effects:** Interacts with the network implicitly when the wrapped function (`fn` or `open_stream`) is called. It uses `threading.Event` via `_wait` to potentially block execution while waiting for a retry delay.
- **Error Handling:** Raises `LLMAPIError` upon permanent failure or when the maximum number of retries defined in `RetryPolicy` is exceeded. It specifically handles `GeneratorExit` in `stream_with_retry` to propagate cancellation correctly.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `random`, `threading`, `dataclasses`, `typing`
- **Internal:** [ai.functions](/ai/functions.py)