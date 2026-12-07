"""
Full-screen terminal handling for the chat UIs.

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
    """Both ends are a terminal: full-screen mode makes sense."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        return bool(stdin.isatty() and stdout.isatty())
    except Exception:
        return False


def pin_console_output() -> None:
    """
    Windows: gives prompt_toolkit a console handle of its own for the whole run.

    prompt_toolkit keeps the standard output handle it finds when it creates its output. llama.cpp's
    quiet loads swap file descriptor 1 with ``dup2``, which on Windows closes the handle behind it:
    after a few model loads the chat would draw on a closed handle ("No Windows console found") or,
    once Windows reuses the number, on some other handle. A duplicate that no descriptor owns is
    never closed. Call it before anything uses prompt_toolkit; elsewhere it does nothing.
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
    """The TUI_FULLSCREEN setting of ``config`` (default true)."""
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
    """Runs the block on the terminal's alternate screen and restores the original one afterwards."""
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
    """A text stream that hands each complete line to ``callback`` (thread-safe)."""

    def __init__(self, callback: Callable[[str], None]):
        super().__init__()
        self._callback = callback
        self._pending = ""
        self._lock = threading.Lock()

    @property
    def encoding(self) -> str:  # some libraries read it
        return "utf-8"

    def isatty(self) -> bool:
        return True  # keep colors: the text ends up on a terminal

    def writable(self) -> bool:
        return True

    def write(self, text) -> int:
        if not isinstance(text, str):
            text = str(text)
        with self._lock:
            self._pending += text
            *lines, self._pending = self._pending.split("\n")
        for line in lines:
            self._emit(line)
        return len(text)

    def flush(self) -> None:
        pass

    def close_line(self) -> None:
        """Emits a last line still waiting for its newline."""
        with self._lock:
            rest, self._pending = self._pending, ""
        if rest:
            self._emit(rest)

    def _emit(self, line: str) -> None:
        # A carriage return redraws the line in place: only the last version is kept.
        line = line.rstrip("\r").rsplit("\r", 1)[-1]
        self._callback(line)


class _FdCapture:
    """Points file descriptor ``fd`` at a pipe whose lines go to ``callback``."""

    def __init__(self, fd: int, callback: Callable[[str], None]):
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
        # Restoring the descriptor closes the pipe's last write end: the pump sees EOF and ends.
        os.dup2(self._saved, self.fd)
        os.close(self._saved)
        self._thread.join(timeout=1)


@contextmanager
def capture_output(callback: Callable[[str], None], enabled: bool = True, native_stderr: bool = True) -> Iterator[None]:
    """
    Redirects printed output to ``callback`` (one call per line) for the duration of the block.

    Args:
        callback: Receives each line, from any thread.
        enabled: False leaves the streams alone.
        native_stderr: Also capture file descriptor 2 (output of native libraries).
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
    A prompt_toolkit output that ignores requests to switch screens.

    ``alt_screen()`` owns the alternate screen for the whole session (model switches, the final
    close), so the application must not leave it when it stops drawing. Everything else is
    delegated to the wrapped output.
    """

    def __init__(self, inner):
        self._inner = inner

    def enter_alternate_screen(self) -> None:
        pass

    def quit_alternate_screen(self) -> None:
        pass

    def __getattr__(self, name):
        return getattr(self._inner, name)
