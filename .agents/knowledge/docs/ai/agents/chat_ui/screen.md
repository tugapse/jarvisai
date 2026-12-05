# Screen Handling (`src/ai/agents/chat_ui/screen.py`)

This file manages low-level terminal interactions, specifically handling full-screen mode, capturing standard output/error streams, and ensuring terminal state restoration.

## Look here to
- How do I force the UI to run without touching the terminal screen?
- Where is the mechanism to capture all text printed during a UI session?
- How can I ensure the terminal state is perfectly restored after a chat UI block finishes?
- What is the `TUI_FULLSCREEN` setting and how is it interpreted?

## Not here
- The definition of `ProgramSetting` is in [ai/config.md](/ai/config.md).
- The core logic for the chat UI itself is not in this file.
- The `prompt_toolkit` integration details are abstracted by `KeepScreenOutput`.

## How it works
### Entering Alternate Screen
1. The `alt_screen` context manager writes `ENTER_ALT_SCREEN` to the provided stream.
2. It registers a `restore` function with `atexit` to ensure cleanup.
3. The code yields control to the block.
4. Upon exiting the block (or error), the `finally` block calls `restore()`, which writes `MOUSE_OFF + SHOW_CURSOR + LEAVE_ALT_SCREEN` and flushes the stream.

### Capturing Standard Output/Error
1. The `capture_output` context manager saves the original `sys.stdout` and `sys.stderr`.
2. It creates `LineWriter` instances for stdout and stderr, redirecting them to the provided `callback`.
3. If `native_stderr` is true, it initializes an `_FdCapture` for file descriptor 2.
4. `sys.stdout` and `sys.stderr` are temporarily replaced with the `LineWriter` instances.
5. Upon exiting, the original streams are restored, and `close_line()` is called on the writers.
6. If `fd_capture` exists, `fd_capture.stop()` is called to restore the original file descriptor.

### Handling Native FD Output
1. The `_FdCapture` constructor duplicates the target file descriptor (`fd`) to a saved copy (`_saved`).
2. It creates a pipe and uses `os.dup2` to point the target `fd` to the pipe's write end.
3. A daemon thread (`_pump`) reads from the pipe's read end, decodes chunks, and passes them to the `LineWriter`'s callback.
4. `stop()` restores the original descriptor using `os.dup2(self._saved, self.fd)` and joins the thread.

## Changing it
### Modifying Terminal State Restoration
1. Change the sequence of characters in `MOUSE_OFF`, `SHOW_CURSOR`, or `LEAVE_ALT_SCREEN` within the `restore` function inside `alt_screen`.
2. Ensure the `atexit.register(restore)` and `atexit.unregister(restore)` calls remain in place to guarantee cleanup.

### Changing Output Capture Behavior
1. To change how output is processed, modify the `LineWriter.write` method to alter how lines are split or how `_emit` processes the text before calling the callback.
2. To change the native stderr capture, modify the `_FdCapture` initialization logic, specifically the `try...except` block in `capture_output`.

## Contracts & pitfalls
- `alt_screen` guarantees restoration of the terminal state via `atexit` and the `finally` block, even on exceptions.
- `LineWriter` is thread-safe for writing via `write()` due to the use of `threading.Lock`.
- `_FdCapture` relies on the thread being daemonized and the `stop()` method being called to properly restore the file descriptor.
- `KeepScreenOutput` must be used when running inside `alt_screen()` to prevent the wrapped output from interfering with the screen state management.

## Configuration
TUI_FULLSCREEN: Controls whether the full-screen mode is active. Default is true.
