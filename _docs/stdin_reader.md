## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| stdin_reader | /ai/stdin_reader.py |

This component provides a robust mechanism for reading input piped into a command-line interface (CLI) program. Its primary responsibility is to prevent the program from indefinitely hanging when `sys.stdin` is open but never written to—a common issue when interacting with external processes like IDEs or agents that leave pipes open. It intelligently handles different types of input streams (TTY, files, pipes) based on whether the program was also provided with other input options.

This utility functions as a specialized input handling service within the application's I/O layer. It interfaces with core logic by calling functions from [ai.functions](/ai/functions.md) and utilizes styling utilities from [ai.color](/ai/color.md) to provide user feedback during waiting periods. It sits between the raw operating system streams and the higher-level processing logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `read_piped_stdin` | Function | Reads input piped into the program. If `has_other_input` is true, it waits up to the specified `wait` time for the first byte before reading to EOF; otherwise, it waits for a hint period. Returns the stripped text or "" if no relevant input is found. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function first checks if the stream is a TTY or closed, returning immediately if so. It then checks the file descriptor mode to determine if the stream is a FIFO or socket. If it's not a pipe/socket, it reads immediately. If it is a pipe/socket, it uses `select.select` to wait. If `has_other_input` is false, it waits for `STDIN_HINT_AFTER` before reading. If `has_other_input` is true, it checks the `AI_STDIN_WAIT` environment variable to determine the timeout, and waits for that duration before reading.
- **Side Effects:** Reads from `sys.stdin` or the provided `stream`. It interacts with the operating system via `os.fstat` and `select.select`. It calls `func.out` and `func.debug` for output.
- **Error Handling:** Catches `ValueError`, `OSError`, and `AttributeError` during initial stream inspection, returning `""` upon failure. It handles `ValueError` when parsing the `AI_STDIN_WAIT` environment variable by defaulting to `STDIN_WAIT_DEFAULT`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_STDIN_WAIT` — Specifies the maximum number of seconds to wait for the first byte when `has_other_input` is true. Defaults to `3.0` seconds if unset.

**Module Dependencies:**
- **Standard/External:** `os`, `select`, `stat`, `sys`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.color](/ai/color.md).