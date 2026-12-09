# StdinReader (`src/ai/stdin_reader.py`)

This file manages reading input piped into the CLI from standard input, specifically handling scenarios where stdin might be an open pipe or socket without immediate data.

## Look here to
- How to read piped input when a prompt was also provided (using `AI_STDIN_WAIT`)?
- How to detect if stdin is a terminal or a pipe/socket?
- What is the default timeout for waiting on stdin when no other input is present?
- How to suppress reading stdin if it's a terminal or closed stream?

## Not here
- The definition of `Color` constants: see [ai/color.md](/ai/color.md).
- The implementation of output functions: see [ai/functions.md](/ai/functions.md).
- The overall CLI argument parsing logic: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Reading piped stdin with other input present
1. The function checks if `stream` is a terminal or closed; if so, it returns "".
2. It checks if the stream is a FIFO or socket using `os.fstat`.
3. If `has_other_input` is true, it determines the wait time, defaulting to `AI_STDIN_WAIT_DEFAULT` (3.0s) or reading from `AI_STDIN_WAIT` environment variable.
4. It calls `select.select` with the calculated wait time.
5. If `select` returns no readable file descriptors, it logs a debug message and returns "".
6. If data is available, it calls `stream.read().strip()` and returns the result.

### Reading piped stdin with no other input present
1. The function checks if `stream` is a terminal or closed; if so, it returns "".
2. It checks if the stream is a FIFO or socket.
3. If `has_other_input` is false, it calls `select.select` with `STDIN_HINT_AFTER` (2.0s).
4. If `select` returns no readable file descriptors, it calls `func.out` to display a waiting prompt and returns "".
5. If data is available, it calls `stream.read().strip()` and returns the result.

## Changing it
### Adjusting the default wait time for piped input
1. Modify the `STDIN_WAIT_DEFAULT` constant in `src/ai/stdin_reader.py`.
2. If the change needs to be configurable via environment variables, update the logic reading `STDIN_WAIT_ENV` in `src/ai/stdin_reader.py`.

### Changing the timeout hint message
1. Modify the string passed to `func.out` within the `if not has_other_input:` block in `src/ai/stdin_reader.py`.

## Contracts & pitfalls
- The function assumes that if `stream.isatty()` is true, no piped input should be read, regardless of other flags.
- When `has_other_input` is true, if the wait times out, the function explicitly ignores the pipe content and returns "".
- The default wait time (`STDIN_WAIT_DEFAULT`) is 3.0 seconds, which can be overridden by the `AI_STDIN_WAIT` environment variable.

## Configuration
AI_STDIN_WAIT: Controls the maximum seconds to wait for the first byte when `has_other_input` is true. Default is 3.0.
AI_STDIN_WAIT: Controls the maximum seconds to wait for the first byte when `has_other_input` is true. Default is 3.0.
