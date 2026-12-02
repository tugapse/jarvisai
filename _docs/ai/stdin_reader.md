## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **stdin_reader** | [ai/stdin_reader.py](/ai/stdin_reader.py) |

This component is responsible for safely reading input that is being piped into the application from another process (e.g., `git diff | ai -m "review"`). Its primary function is to prevent the program from hanging indefinitely when reading from a standard input stream that is open but never written to by the parent process, which can occur in complex execution environments like IDEs or agent workflows.

It acts as a specialized input handler within the application's I/O layer. It determines the nature of the input stream—whether it's a terminal, a regular file, or a pipe/socket—and applies different reading strategies based on whether other input methods (like `--msg` or `--task`) were provided to the main execution flow, coordinating with components like [ai/functions.md](/ai/functions.md) for output.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `read_piped_stdin()` | Function | Reads input piped into the program. If `has_other_input` is true, it waits up to `wait` seconds for the first byte before reading to EOF; otherwise, it waits indefinitely (with a hint) or reads immediately if no other input is present. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function first checks if the stream is a TTY or closed, returning early if so. It then checks the file descriptor mode to distinguish between standard file I/O and pipe/socket I/O. If it's a pipe/socket, it uses `select.select` to implement timed waiting based on the `has_other_input` flag and the `AI_STDIN_WAIT` environment variable.
- **Side Effects:** Interacts with `sys.stdin` and performs blocking/non-blocking I/O operations via `select.select` and `stream.read()`. It also calls `func.out` and `func.debug` for user feedback or logging.
- **Error Handling:** Catches `ValueError`, `OSError`, and `AttributeError` during file status checks, returning an empty string upon failure. It also handles `ValueError` when parsing the `AI_STDIN_WAIT` environment variable, defaulting to `STDIN_WAIT_DEFAULT`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_STDIN_WAIT` — Specifies the maximum number of seconds to wait for the first byte when input is piped and another input method was provided. Defaults to `3.0`.

**Module Dependencies:**
- **Standard/External:** `os`, `select`, `stat`, `sys`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/color.md](/ai/color.md)
