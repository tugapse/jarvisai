"""Full-screen terminal handling for the chat UIs.

- ``alt_screen()`` switches the terminal to its alternate screen (``ESC[?1049h``, which also saves
  the cursor) and always switches back (``ESC[?1049l``) when the block ends, even on an error or
  at interpreter exit, so the shell looks exactly as it did before the chat opened.
- ``capture_output()`` sends everything printed while the UI runs (``sys.stdout``/``sys.stderr``,
  and native code writing to file descriptor 2, e.g. llama.cpp) to a callback instead of the
  terminal, where it would break the full-screen drawing.
- ``KeepScreenOutput`` wraps a prompt_toolkit output so a ``full_screen`` application draws on the
  screen ``alt_screen()`` opened instead of switching screens itself.
"""

import atexit
import codecs
import io
import os
import sys
import threading
from contextlib import contextmanager
from typing import Callable, Iterator, Optional, TextIO

ENTER_ALT_SCREEN = "\x1b[?1049h\x1b[H\x1b[2J"
LEAVE_ALT_SCREEN = "\x1b[?1049l"
SHOW_CURSOR = "\x1b[?25h"
# Mouse modes prompt_toolkit may leave on if it is stopped abruptly.
MOUSE_OFF = "\x1b[?1000l\x1b[?1003l\x1b[?1006l\x1b[?1015l"


def is_interactive(stdin: Optional[TextIO] = None, stdout: Optional[TextIO] = None) -> bool:
    """
    Checks if both standard input and standard output are connected to a terminal.

    Args:
        stdin: The input stream to check. Defaults to sys.stdin.
        stdout: The output stream to check. Defaults to sys.stdout.

    Returns:
        bool: True if both streams are TTYs, False otherwise.
    """
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        return bool(stdin.isatty() and stdout.isatty())
    except Exception:
        return False


def pin_console_output() -> None:
    """
    Windows: Gives prompt_toolkit a console handle of its own for the whole run.

    This function is necessary on Windows when using libraries like llama.cpp that
    might duplicate file descriptors, preventing prompt_toolkit from drawing correctly
    on the standard output handle. It duplicates the original stdout handle to ensure
    prompt_toolkit uses a persistent, owned handle.
    """
    if sys.platform != "win32" or not is_interactive():
        return
    import ctypes
    from ctypes import wintypes
    from prompt_toolkit.application.current import get_app_session

    STD_OUTPUT_HANDLE = -11
    DUPLICATE_SAME_ACCESS = 0x2
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.DuplicateHandle.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE,
                                         ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL,
                                         wintypes.DWORD]
    kernel32.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]

    original = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
    process = kernel32.GetCurrentProcess()
    own = wintypes.HANDLE()
    if not kernel32.DuplicateHandle(process, original, process, ctypes.byref(own), 0, False, DUPLICATE_SAME_ACCESS):
        return
    kernel32.SetStdHandle(STD_OUTPUT_HANDLE & 0xFFFFFFFF, own)
    try:
        get_app_session().output  # created now with ``own``, which stays open for the whole run
    except Exception:
        pass  # not a console after all: whoever draws first reports it
    finally:
        kernel32.SetStdHandle(STD_OUTPUT_HANDLE & 0xFFFFFFFF, original)


def fullscreen_setting(config) -> bool:
    """
    Determines the fullscreen setting from a configuration object.

    Args:
        config: The configuration object containing program settings.

    Returns:
        bool: True if fullscreen mode is enabled, False otherwise.
    """
    from ai.config import ProgramSetting

    try:
        value = config.get(ProgramSetting.TUI_FULLSCREEN) if config is not None else None
    except Exception:
        value = None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "off")
    return True


@contextmanager
def alt_screen(stream: Optional[TextIO] = None, enabled: bool = True) -> Iterator[None]:
    """
    Context manager that runs a block of code on the terminal's alternate screen.

    This ensures the terminal state is restored exactly as it was before the block
    executes, even if errors occur.

    Args:
        stream: The stream to write to. Defaults to sys.__stdout__.
        enabled: If False, the context manager yields immediately without changing the screen state.

    Yields:
        None: Execution continues within the alternate screen context.
    """
    if not enabled:
        yield
        return
    stream = stream or sys.__stdout__
    restored = False

    def restore() -> None:
        nonlocal restored
        if restored:
            return
        restored = True
        try:
            stream.write(MOUSE_OFF + SHOW_CURSOR + LEAVE_ALT_SCREEN)
            stream.flush()
        except Exception:
            pass

    stream.write(ENTER_ALT_SCREEN)
    stream.flush()
    atexit.register(restore)
    try:
        yield
    finally:
        restore()
        atexit.unregister(restore)


class LineWriter(io.TextIOBase):
    """
    A text stream wrapper that directs every complete line written to a provided callback.

    This class buffers output internally and emits lines only when a newline character
    is encountered, ensuring the callback receives clean, complete lines.
    """

    def __init__(self, callback: Callable[[str], None]):
        """
        Initializes the LineWriter.

        Args:
            callback: A callable function that accepts a single string (the line)
                      to be processed.
        """
        super().__init__()
        self._callback = callback
        self._pending = ""
        self._lock = threading.Lock()

    @property
    def encoding(self) -> str:  # some libraries read it
        """Returns the encoding used by this stream."""
        return "utf-8"

    def isatty(self) -> bool:
        """
        Returns True, indicating that this stream behaves like a terminal, which is
        necessary for certain drawing logic.
        """
        return True  # keep colors: the text ends up on a terminal

    def writable(self) -> bool:
        """Returns True, indicating that the stream can accept data."""
        return True

    def write(self, text) -> int:
        """
        Writes text to the stream, buffering it until a newline is found, and then
        calling the callback for each complete line.

        Args:
            text: The string content to write.

        Returns:
            int: The number of characters written.
        """
        if not isinstance(text, str):
            text = str(text)
        with self._lock:
            self._pending += text
            *lines, self._pending = self._pending.split("\n")
        for line in lines:
            self._emit(line)
        return len(text)

    def flush(self) -> None:
        """
        Flushes the stream. In this implementation, flushing does nothing as line
        emission is handled by the newline logic.
        """
        pass

    def close_line(self) -> None:
        """
        Emits any remaining text in the internal buffer that was not terminated by a newline.
        """
        with self._lock:
            rest, self._pending = self._pending, ""
        if rest:
            self._emit(rest)

    def _emit(self, line: str) -> None:
        """
        Internal method to process and emit a line to the callback.

        It strips carriage returns and ensures only the last segment of a line
        (if multiple carriage returns exist) is passed to the callback.

        Args:
            line: The line string to emit.
        """
        # A carriage return redraws the line in place: only the last version is kept.
        line = line.rstrip("\r").rsplit("\r", 1)[-1]
        self._callback(line)


class _FdCapture:
    """
    Manages capturing output from a specific file descriptor (fd) by redirecting it
    to a pipe and reading from that pipe in a background thread.

    This allows capturing low-level output (like from llama.cpp) without interfering
    with the main application's stdout/stderr redirection.
    """

    def __init__(self, fd: int, callback: Callable[[str], None]):
        """
        Initializes the FD capture mechanism.

        Args:
            fd: The file descriptor number to capture output from.
            callback: The function to call when a line of output is captured.
        """
        self.fd = fd
        self.writer = LineWriter(callback)
        self._saved = os.dup(fd)
        read_end, write_end = os.pipe()
        os.dup2(write_end, fd)
        os.close(write_end)
        self._read_end = read_end
        self._thread = threading.Thread(target=self._pump, daemon=True, name=f"fd{fd}-capture")
        self._thread.start()

    def _pump(self) -> None:
        """
        The background thread function that continuously reads data from the pipe
        and passes it to the LineWriter for callback emission.
        """
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                chunk = os.read(self._read_end, 4096)
                if not chunk:
                    break
                self.writer.write(decoder.decode(chunk))
        except OSError:
            pass
        finally:
            os.close(self._read_end)
        self.writer.write(decoder.decode(b"", final=True))
        self.writer.close_line()

    def stop(self) -> None:
        """
        Stops the background capture thread and restores the original file descriptor.

        This is achieved by duplicating the saved descriptor back onto the original FD,
        which signals EOF to the reading thread.
        """
        # Restoring the descriptor closes the pipe's last write end: the pump sees EOF and ends.
        os.dup2(self._saved, self.fd)
        os.close(self._saved)
        self._thread.join(timeout=1)


@contextmanager
def capture_output(callback: Callable[[str], None], enabled: bool = True, native_stderr: bool = True) -> Iterator[None]:
    """
    Context manager that redirects standard output (stdout) and standard error (stderr)
    to a callback function for the duration of the block.

    This allows capturing all printed output into a callback instead of displaying it
    on the terminal, which is necessary for full-screen UI drawing.

    Args:
        callback: The function that receives each line of output.
        enabled: If False, the streams are left untouched.
        native_stderr: If True, file descriptor 2 (stderr) is also captured using
                       a low-level file descriptor capture mechanism.

    Yields:
        None: Execution continues with stdout/stderr redirected.
    """
    if not enabled:
        yield
        return
    saved_out, saved_err = sys.stdout, sys.stderr
    out = LineWriter(callback)
    err = LineWriter(callback)
    fd_capture = None
    if native_stderr:
        try:
            sys.__stderr__.flush()
            fd_capture = _FdCapture(2, callback)
        except (OSError, AttributeError, ValueError):
            fd_capture = None
    sys.stdout, sys.stderr = out, err
    try:
        yield
    finally:
        sys.stdout, sys.stderr = saved_out, saved_err
        out.close_line()
        err.close_line()
        if fd_capture is not None:
            fd_capture.stop()


class KeepScreenOutput:
    """
    A wrapper for a prompt_toolkit output object that prevents it from attempting to
    switch the terminal screen.

    This is used when the main application (controlled by ``alt_screen()``) is responsible
    for managing the alternate screen state, ensuring that the wrapped output does not
    conflict with the main UI's screen management.
    """

    def __init__(self, inner):
        """
        Initializes the wrapper with the inner output object.

        Args:
            inner: The original prompt_toolkit output object.
        """
        self._inner = inner

    def enter_alternate_screen(self) -> None:
        """
        Passes the call through to the inner object, effectively ignoring the screen switch request.
        """
        pass

    def quit_alternate_screen(self) -> None:
        """
        Passes the call through to the inner object, effectively ignoring the screen switch request.
        """
        pass

    def __getattr__(self, name):
        """
        Delegates attribute access to the wrapped inner object.

        Args:
            name: The name of the attribute being accessed.

        Returns:
            The attribute from the inner object.
        """
        return getattr(self._inner, name)