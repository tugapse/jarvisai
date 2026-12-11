# OutputPrinter (`ai/extras/output_printer.py`)

This file manages the formatting and timing of how LLM output tokens are displayed to the console based on the configured printing mode.

## Look here to
- How do I change the buffering logic for 'line' mode when a newline character is encountered?
- Where can I adjust the token count threshold for 'every_x_tokens' printing?
- How is the final buffered content retrieved when the stream ends, specifically for the Voice Module?
- What happens if an unrecognized `print_mode` is passed during initialization?

## Not here
- The core logging functionality is handled by `ai.functions.log`.
- The primary entry point for stream processing is handled by the caller using `process_and_print`.
- The definition of the available print modes is documented in the `__init__` signature.

## How it works
### Processing a Token
1. `process_and_print` receives a `token_to_display`.
2. It calls `process_token` to determine if the token should be printed immediately or buffered.
3. If `process_token` returns a non-None string, `func.out` prints it immediately to stdout.
4. If `process_token` returns None, the token is buffered internally according to the `print_mode`.

### Handling 'line' Mode
1. `process_token` appends the token to `self.line_buffer`.
2. If `\n` is found in `self.line_buffer`, the buffer is split; all but the last part are returned as printed output, and `self.line_buffer` is reset to the last part.
3. Otherwise, `None` is returned, and the token remains buffered.

### Handling 'every_x_tokens' Mode
1. `process_token` appends the token to `self.token_buffer` and increments `self.buffered_token_count`.
2. If `self.buffered_token_count` meets or exceeds `self.tokens_per_print`, the current `self.token_buffer` is returned, and both the buffer and count are reset.
3. Otherwise, `None` is returned.

### Handling 'line_or_x_tokens' Mode
1. `process_token` appends the token to `self.line_buffer` and increments `self.buffered_token_count`.
2. It first checks for `\n` in `self.line_buffer`; if found, the preceding lines are returned, `self.line_buffer` is updated, and `self.buffered_token_count` is reset.
3. If no newline is found, it checks if `self.buffered_token_count` meets `self.tokens_per_print`; if true, the current `self.line_buffer` is returned, and both the buffer and count are reset.
4. If neither condition is met, `None` is returned.

### Finalizing Buffers
1. `flush_buffers` is called to print any remaining content based on the `print_mode` (e.g., if the stream ends mid-line or mid-token batch).
2. `flush` returns the final remaining content from the relevant buffer, allowing external capture.

## Changing it
### Modifying 'line' mode behavior
1. Adjust the logic inside `process_token` for `print_mode == "line"` to change how `self.line_buffer` is split or what is returned when `\n` is found.
2. Ensure `flush_buffers` correctly handles the final state of `self.line_buffer` if the stream ends without a final newline.

### Changing token limit for 'every_x_tokens'
1. Modify the `tokens_per_print` initialization logic in `__init__` to accept a different default or validation rule.
2. Update the comparison logic within `process_token` for `print_mode == "every_x_tokens"` to use the new threshold.

## Contracts & pitfalls
- `process_and_print` relies on `func.out` being available and functioning correctly for immediate output.
- `flush_buffers` and `flush` must be called after all tokens are processed to ensure no data is lost, especially for modes other than "token".
- In `line_or_x_tokens`, the reset of `self.buffered_token_count` is tied to either a newline being processed or the token limit being hit; this coupling must be maintained.
- The `flush` method is specifically designed to allow the Orchestrator to capture the final text for the Voice Module.

## Configuration
No configuration.
