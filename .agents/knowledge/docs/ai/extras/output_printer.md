# OutputPrinter (`src/ai/extras/output_printer.py`)

This file manages the formatting and timing of how LLM output tokens are sent to the console based on a configured print mode.

## Look here to
- how to change the buffering logic for 'line' mode when a newline character is encountered
- how to adjust the token threshold for 'every_x_tokens' mode
- what happens when an unrecognized `print_mode` is passed to `OutputPrinter`
- how to retrieve the final buffered content after the stream ends using `flush()`

## Not here
- the core logic for token generation or LLM interaction (handled elsewhere)
- the definition of the `func.out` or `func.log` functions ([ai/functions.md](/ai/functions.md))

## How it works
### Processing a single token
1. `process_and_print` calls `process_token` with the input token.
2. `process_token` checks `self.print_mode`:
    - If "token", it returns the token immediately.
    - If "line", it appends to `self.line_buffer`; if `\n` is found, it returns the preceding lines and updates `self.line_buffer` to the last segment.
    - If "every_x_tokens", it appends to `self.token_buffer` and increments `self.buffered_token_count`; if the count meets `self.tokens_per_print`, it returns the buffered text and resets the count/buffer.
    - If "line_or_x_tokens", it appends to both buffers and increments the count; it checks for `\n` first (if found, it prints the segment and resets the count); otherwise, it checks if `self.buffered_token_count` meets the limit (if so, it prints the buffer and resets the count).
    - If unknown, it calls `func.log` and returns the token directly.
3. If `process_token` returns a non-None string, `process_and_print` calls `func.out` to display it.

### Flushing buffers at stream end
1. `flush_buffers` (or `flush`) checks `self.print_mode`.
2. Based on the mode, it checks the relevant buffer (`self.line_buffer` or `self.token_buffer`).
3. If content exists, it calls `func.out` (or returns it via `flush()`), clears the buffer, and resets counters if necessary.

## Changing it
### Modifying 'line' mode behavior
1. Change the logic within the `elif self.print_mode == "line":` block in `process_token` to alter how `self.line_buffer` is split or what is returned when `\n` is found.
2. Ensure that if the splitting logic is changed, the expectation of `flush_buffers` remains consistent for the final segment.

### Adjusting token limits for buffered modes
1. Modify the `self.tokens_per_print` initialization in `__init__` or change the comparison logic in `process_token` for "every_x_tokens" or "line_or_x_tokens".
2. If changing the default, ensure the `max(1, tokens_per_print)` safeguard is still appropriate for the new use case.

## Contracts & pitfalls
- `process_and_print` relies on `func.out(..., end="", flush=True)` to ensure immediate display when a token is ready.
- In "line_or_x_tokens" mode, if a newline is present, `self.buffered_token_count` is reset to 0, overriding any token count accumulation for that segment.
- The `flush()` method is the designated way to retrieve final content; relying on `flush_buffers` without calling `flush()` might lead to lost data if the final state isn't handled correctly by the caller.

## Configuration
No configuration.
