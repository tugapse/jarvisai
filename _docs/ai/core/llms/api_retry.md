## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **api_retry** | [src/ai/core/llms/api_retry.py](/src/ai/core/llms/api_retry.py) |

This component provides a robust framework for handling transient failures when interacting with external Large Language Model (LLM) APIs, such as Gemini or OpenAI-compatible services. Its primary responsibility is to automatically retry requests that fail due to temporary issues like timeouts, rate limiting (429), or server unavailability (5xx), using an exponential backoff strategy. It distinguishes between transient errors, which warrant a retry, and permanent errors (like invalid API keys), which cause immediate failure.

This module acts as a critical service layer component within the application's LLM interaction pipeline. It wraps the raw API calls, ensuring that the higher-level logic consuming the LLM service only needs to handle permanent failures. It relies on configuration defined in [ai/core/llms/api_retry.md] for retry parameters and utilizes logging utilities from [ai/functions.md] to report retry attempts.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LLMAPIError` | Class | Represents a failure during a remote model call that is not due to the model's output. Stores provider, transient status, HTTP status, and attempt count. |
| `status_of` | Function | Attempts to extract the best-effort HTTP status code from an SDK exception object. |
| `is_transient` | Function | Determines if a given exception warrants a retry based on status codes, exception types, or internal hints. |
| `retry_after_seconds` | Function | Checks an exception's response headers for a `Retry-After` value to honor server-suggested delays. |
| `RetryPolicy` | Class | Defines the parameters for the retry mechanism, including max retries, base delay, and timeouts. |
| `RetryPolicy.from_config` | Class Method | Instantiates a `RetryPolicy` object by parsing configuration dictionaries. |
| `RetryPolicy.delay` | Method | Calculates the appropriate backoff delay for a given attempt, incorporating jitter and `Retry-After` headers. |
| `wrap_error` | Function | Wraps a caught exception into an `LLMAPIError`, determining if the error is transient and setting appropriate metadata. |
| `_wait` | Function | Pauses execution for a specified duration, respecting an optional stop event. |
| `call_with_retry` | Function | Executes a synchronous function call, automatically retrying on transient errors according to the provided `RetryPolicy`. |
| `stream_with_retry` | Function | Executes a streaming function call, retrying transient errors that occur before the first chunk, but failing immediately if an error occurs after data has been yielded. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system uses `is_transient` to classify errors. `call_with_retry` implements a standard exponential backoff loop, calculating delays via `RetryPolicy.delay` and pausing using `_wait`. `stream_with_retry` manages state (`delivered`) to differentiate between pre-stream and post-stream failures, ensuring partial success is correctly reported via `LLMAPIError(partial=True)`.
- **Side Effects:** Interacts with the system clock via `threading.Event().wait()` for delays. It also calls `func.log` from [ai/functions.md] to record retry events.
- **Error Handling:** Catches general `Exception`s. If an error is non-transient or the maximum retry count is exceeded, it raises a definitive `LLMAPIError`. It specifically handles `GeneratorExit` in streaming mode to allow for graceful shutdown.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `random`, `threading`, `dataclasses`, `typing`
- **Internal:** [ai/functions.md]
