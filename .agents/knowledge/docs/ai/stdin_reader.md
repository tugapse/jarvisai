# stdin_reader.py (`src/ai/stdin_reader.py`)

This file handles reading input piped into the CLI from standard input, specifically designed to prevent the program from hanging when stdin is open but never written to.

## Look here to
- How to read piped input when a prompt was also provided via other arguments?
- How to configure the timeout for waiting on piped stdin when other input is present?
- Where is the logic to detect if stdin is a pipe or socket versus a regular file?
- How to suppress reading stdin if the stream is a TTY or closed?

## Not here
- The definition of the `Color` object: found in [ai/color.md](/ai/color.md).
- The implementation of output functions like `func.out` or `func.debug`: found in [ai/functions.md](/ai/functions.md).
- The overall CLI argument parsing structure: handled elsewhere.

## How it works
### Reading piped stdin when no other input is present
1. Check if the stream is not a TTY and is not closed.
2. If the stream is a FIFO or socket, use `select.select` with a timeout of `STDIN_HINT_AFTER` (2.0s).
3. If `select` returns empty, print a waiting message using `func.out` and return.
4. If data is available or timeout occurs, read all input from the stream and return the stripped result.

### Reading piped stdin when other input is present
1. Check if the stream is not a TTY and is not closed.
2. If the stream is a FIFO or socket, check the `AI_STDIN_WAIT` environment variable, defaulting to `STDIN_WAIT_DEFAULT` (3.0s).
3. Use `select.select` with a timeout determined by the configured wait time.
4. If `select` returns empty, log a debug message using `func.debug` and return an empty string.
5. If data is available, read all input from the stream and return the stripped result.

## Changing it
### Adjusting the default wait time for piped input
1. Modify the `STDIN_WAIT_DEFAULT` constant in `src/ai/stdin_reader.py`.
2. If the change affects behavior when `AI_STDIN_WAIT` is not set, ensure documentation reflects the new default.

### Changing the timeout for waiting on stdin when no other input is present
1. Modify the `STDIN_HINT_AFTER` constant in `src/ai/stdin_reader.py`.
2. This affects the timing of the yellow warning message displayed to the user.

## Contracts & pitfalls
- The function assumes that if `stream.isatty()` is true, no reading should occur, regardless of other conditions.
- When `has_other_input` is true, the function relies on the `AI_STDIN_WAIT` environment variable being parsable as a float, falling back to `STDIN_WAIT_DEFAULT` on `ValueError`.
- The function only reads until EOF once data is detected in a pipe/socket scenario.

## Configuration
AI_STDIN_WAIT: Controls the maximum seconds to wait for the first byte when `has_other_input` is true. Default is 3.0.
AI_STDIN_HINT_AFTER: Controls the seconds before printing a waiting hint when `has_other_input` is false. Default is 2.0.
