"""Scrollable transcript for the full-screen chat UI.

Committed output (ANSI text) is kept as logical lines, wrapped to the window width when drawn
(and again after a resize). Only the visible rows are turned into fragments, so a long session
costs nothing per frame. The view follows new output until the user scrolls up; it then stays
put and the last row says how many lines arrived below.
"""

import threading
from typing import List, Optional, Tuple

from prompt_toolkit.formatted_text import ANSI, to_formatted_text
from prompt_toolkit.layout.controls import UIContent, UIControl
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.utils import get_cwidth
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Retrieves a localized string using the provided key and arguments."""
    return LocaleService.get_instance().get(f"agents.chat_ui.transcript.{key}", **kwargs)


Fragment = Tuple[str, str]
Row = List[Fragment]

MAX_LINES = 5000
WHEEL_ROWS = 3


def wrap_fragments(fragments: List[Fragment], width: int) -> List[Row]:
    """
    Splits one line of fragments into rows at most ``width`` cells wide.

    Args:
        fragments: A list of (style, text) tuples representing the line content.
        width: The maximum character width for wrapping.

    Returns:
        A list of rows, where each row is a list of fragments.
    """
    width = max(1, width)
    rows: List[Row] = [[]]
    used = 0
    for style, text in fragments:
        if "[ZeroWidthEscape]" in style:
            continue
        chunk = ""
        for char in text:
            w = get_cwidth(char)
            if used + w > width and used > 0:
                if chunk:
                    rows[-1].append((style, chunk))
                rows.append([])
                chunk, used = "", 0
            chunk += char
            used += w
        if chunk:
            rows[-1].append((style, chunk))
    return rows


class Transcript:
    """
    Manages the history of conversation lines, handling wrapping, truncation, and scrolling.

    This class is thread-safe for appending new output.
    """

    def __init__(self, max_lines: int = MAX_LINES):
        """
        Initializes the Transcript.

        Args:
            max_lines: The maximum number of lines to retain in the transcript.
        """
        self.max_lines = max_lines
        self._lines: List[str] = []
        self._wrapped: List[Optional[List[Row]]] = []
        self._width = 0
        self._lock = threading.Lock()
        # First visible row while scrolled up; None = follow the end.
        self.top: Optional[int] = None
        self.height = 0  # rows of the window, from the last draw
        self._dropped_rows = 0  # rows removed from the start since the last draw

    # ---------------------------------------------------------------- content

    def append(self, text: str) -> None:
        """
        Adds committed output (may hold several lines) to the transcript.

        If the line count exceeds max_lines, older lines are truncated.
        """
        with self._lock:
            for line in str(text).split("\n"):
                self._lines.append(line)
                self._wrapped.append(None)
            overflow = len(self._lines) - self.max_lines
            if overflow > 0:
                if self._width:
                    self._dropped_rows += sum(len(w) for w in self._wrapped[:overflow] if w is not None)
                del self._lines[:overflow]
                del self._wrapped[:overflow]

    def clear(self) -> None:
        """Clears all content from the transcript."""
        with self._lock:
            self._lines.clear()
            self._wrapped.clear()
            self.top = None

    @property
    def lines(self) -> List[str]:
        """
        Returns a copy of all stored lines in the transcript.

        Returns:
            List[str]: A list of all conversation lines.
        """
        with self._lock:
            return list(self._lines)

    def rows(self, width: int) -> List[Row]:
        """
        Generates all rows for the transcript, wrapping lines to the specified width.

        This method caches the wrapping results based on the width.

        Args:
            width: The display width used for wrapping.

        Returns:
            List[Row]: A flattened list of all rows across all lines.
        """
        with self._lock:
            if width != self._width:
                self._width = width
                self._wrapped = [None] * len(self._lines)
                self._dropped_rows = 0
            out: List[Row] = []
            for i, line in enumerate(self._lines):
                wrapped = self._wrapped[i]
                if wrapped is None:
                    wrapped = wrap_fragments(to_formatted_text(ANSI(line)), width)
                    self._wrapped[i] = wrapped
                out.extend(wrapped)
            if self.top is not None and self._dropped_rows:
                self.top = max(0, self.top - self._dropped_rows)
            self._dropped_rows = 0
            return out

    # ---------------------------------------------------------------- scrolling

    @property
    def following(self) -> bool:
        """
        Checks if the view is currently set to follow the latest content.

        Returns:
            bool: True if the view is following the end, False otherwise.
        """
        return self.top is None

    def scroll(self, delta: int, total_rows: Optional[int] = None) -> None:
        """
        Moves the view by a specified delta.

        If total_rows is None, it calculates the total rows based on the current width.
        Reaching the end follows it again.

        Args:
            delta: The number of rows to scroll (positive for down, negative for up).
            total_rows: Optional total number of rows available.
        """
        total = total_rows if total_rows is not None else len(self.rows(self._width or 80))
        height = max(1, self.height)
        last_top = max(0, total - height)
        top = last_top if self.top is None else self.top
        top = max(0, min(last_top, top + delta))
        self.top = None if top >= last_top else top

    def page(self, direction: int) -> None:
        """
        Scrolls the view by one full page.

        Args:
            direction: 1 for down, -1 for up.
        """
        self.scroll(direction * max(1, self.height - 2))

    def to_start(self) -> None:
        """Sets the view to the very beginning of the transcript."""
        self.top = 0 if self.height else None

    def to_end(self) -> None:
        """Sets the view to follow the latest content."""
        self.top = None

    def visible(self, width: int, height: int) -> Tuple[List[Row], int]:
        """
        Determines which rows are visible within the given viewport dimensions.

        Args:
            width: The width of the display area.
            height: The height of the display area.

        Returns:
            Tuple[List[Row], int]: A tuple containing the rows to draw and the count of rows below the view.
        """
        self.height = height
        rows = self.rows(width)
        total = len(rows)
        if self.top is None or total <= height:
            self.top = None
            return rows[-height:] if height else [], 0
        last_top = max(0, total - height)
        top = min(self.top, last_top)
        self.top = None if top >= last_top else top
        below = total - (top + height)
        return rows[top:top + height], max(0, below)


class TranscriptControl(UIControl):
    """
    A UIControl that renders the Transcript content and handles mouse wheel scrolling.
    """

    def __init__(self, transcript: Transcript):
        """
        Initializes the TranscriptControl.

        Args:
            transcript: The Transcript instance to display.
        """
        self.transcript = transcript

    def is_focusable(self) -> bool:
        """
        Checks if this control can receive focus.

        Returns:
            bool: Always False for this control.
        """
        return False

    def create_content(self, width: int, height: int) -> UIContent:
        """
        Generates the UIContent based on the current state of the transcript.

        Args:
            width: The available width of the UI area.
            height: The available height of the UI area.

        Returns:
            UIContent: The content to be drawn by the prompt_toolkit.
        """
        rows, below = self.transcript.visible(width, height)
        rows = list(rows)
        if below and rows:
            label = (" " + _t("status.more_lines_below", below=below, below1='s' if below != 1 else '') + " ")
            rows[-1] = [("bg:#3a3a3a #dddddd", label.ljust(width)[:width])]
        return UIContent(get_line=lambda i: rows[i] if i < len(rows) else [], line_count=len(rows))

    def mouse_handler(self, mouse_event):
        """
        Handles mouse wheel events to scroll the transcript.

        Args:
            mouse_event: The mouse event object.

        Returns:
            Optional[None]: None if the event was handled, NotImplemented otherwise.
        """
        if mouse_event.event_type == MouseEventType.SCROLL_UP:
            self.transcript.scroll(-WHEEL_ROWS)
            return None
        if mouse_event.event_type == MouseEventType.SCROLL_DOWN:
            self.transcript.scroll(WHEEL_ROWS)
            return None
        return NotImplemented