# Screen Handling (`src/ai/agents/chat_ui/screen.py`)

This file manages low-level terminal interactions, specifically handling full-screen modes, capturing standard output/error streams, and ensuring terminal state is correctly restored.

## Look here to
- How to force the chat UI to run without altering the terminal's visual state?
- Where is the mechanism to capture all text output (stdout/stderr) during a UI session?
- How to ensure the terminal returns to its original state after a chat session, even on failure?
- How to handle Windows-specific console output redirection for prompt_toolkit?

## Not here
- The definition of the `TUI_FULLSCREEN` setting: found in [ai/config.md](/ai/config.md).
- The implementation details of the prompt_toolkit application session: referenced via `get_app_session()` within `pin_console_output`.

## How it works
### Entering Alternate Screen Mode
1. The `alt_screen` context manager writes `ENTER_ALT_SCREEN` to the provided stream.
2. `atexit.register(restore)` is called to ensure cleanup.
3. The code yields control to the block.
4. Upon exiting the block (or error), the `finally` block calls `restore()`, which writes `MOUSE_OFF + SHOW_CURSOR + LEAVE_ALT_SCREEN` to the stream, and then unregisters the cleanup function.

### Capturing Standard Output
1. The `capture_output` context manager saves the original `sys.stdout` and `sys.stderr`.
2. It replaces `sys.stdout` and `sys.stderr` with instances of `LineWriter`, which buffers output.
3. If `native_stderr` is true, it initializes `_FdCapture` for file descriptor 2, which runs a background thread (`_pump`) to read from a pipe and feed the `LineWriter`.
4. The code yields control.
5. In the `finally` block, the original streams are restored, and `close_line()` is called on the writers.
6. If `fd_capture` exists, `fd_capture.stop()` is called to restore the original file descriptor.

### Windows Console Pinning
1. `pin_console_output` checks if the platform is "win32" and if the environment is interactive.
2. It uses `ctypes` to get the original standard output handle (`original`).
3. It duplicates this handle into a new handle (`own`) using `DuplicateHandle`.
4. It sets the standard output handle (`STD_OUTPUT_HANDLE`) to the new handle (`own`).
5. It attempts to use the application session's output to ensure the new handle is active.
6. Finally, it restores the original handle.

## Changing it
### Modifying the Alternate Screen Behavior
1. Adjust the terminal escape sequences (`ENTER_ALT_SCREEN`, `LEAVE_ALT_SCREEN`, `MOUSE_OFF`, `SHOW_CURSOR`) if different terminal control is required.
2. If the cleanup logic needs to be conditional, modify the `restore` function inside `alt_screen`.
3. Ensure `atexit.register` and `atexit.unregister` are correctly paired around the `try...finally` block in `alt_screen`.

### Changing Output Capture Logic
1. To change how lines are processed, modify the `_emit` method in `LineWriter` to alter how `line` is stripped or processed before calling `self._callback`.
2. To change the capture mechanism for native output, modify the `_FdCapture` class, specifically the `_pump` method, to change the read buffer size or the decoding logic.
3. To disable native stderr capture, set `native_stderr=False` when calling `capture_output`.

## Contracts & pitfalls
- `alt_screen` guarantees restoration of the terminal state via `atexit.register(restore)` and `finally` block execution, even on exceptions.
- `LineWriter` is thread-safe due to the use of `threading.Lock` around `_pending` modification.
- `_FdCapture` relies on the background thread (`_pump`) terminating cleanly when `stop()` is called by restoring the original descriptor, which must be handled correctly.
- `KeepScreenOutput` assumes that the caller of `alt_screen()` is responsible for managing the entire session lifecycle, as it explicitly ignores screen switching requests.

## Configuration
No configuration.
