"""Inline session picker used by ``ai agent --resume``.

    Resume an agent session  (↑/↓ move · type to filter · enter open · esc cancel)
    filter: api_
    ❯ 2m ago    3f2a91c0  12 turns  Build a new API endpoint
      yesterday 9be01d22   4 turns  Fix the failing tests
"""

import time
from typing import Any, Dict, List, Optional

from prompt_toolkit.application import Application
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl

from ai.agents.chat_ui import renderer as R
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"agents.chat_ui.session_picker.{key}", **kwargs)


VISIBLE_ROWS = 12


def format_age(timestamp: float, now: Optional[float] = None) -> str:
    """
    Calculates a human-friendly relative time string from a Unix timestamp.

    Args:
        timestamp: The time of the event as a Unix timestamp.
        now: The current time as a Unix timestamp. Defaults to time.time().

    Returns:
        A string representing the time elapsed (e.g., '5m ago', 'yesterday').
    """
    delta = max(0, int((now or time.time()) - timestamp))
    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    if delta < 172800:
        return "yesterday"
    return f"{delta // 86400}d ago"


def _one_line(text: Any, limit: int) -> str:
    """
    Trims text to a specified limit, appending '...' if truncated.

    Args:
        text: The input text.
        limit: The maximum allowed length of the resulting string.

    Returns:
        The truncated or original string.
    """
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "..."


def filter_sessions(sessions: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """
    Filters a list of sessions based on a search query.

    The search is case-insensitive and checks the session ID, user request,
    and last user message.

    Args:
        sessions: The list of all session dictionaries.
        query: The search string.

    Returns:
        A list of sessions matching the query.
    """
    query = query.strip().lower()
    if not query:
        return list(sessions)
    return [
        s for s in sessions
        if query in str(s.get("session_id", "")).lower()
        or query in str(s.get("user_request") or "").lower()
        or query in str(s.get("last_user_message") or "").lower()
    ]


def render_session_row(session: Dict[str, Any], selected: bool, width: int = 100, now: Optional[float] = None) -> str:
    """
    Renders a single session row string for display in the picker UI.

    Args:
        session: The session dictionary containing session data.
        selected: Boolean indicating if this row is currently selected.
        width: The available width for the row rendering.
        now: The current time timestamp for age calculation.

    Returns:
        A formatted string representing the session row.
    """
    age = format_age(session.get("updated_at", 0), now)
    turns = session.get("turns", 0)
    request = session.get("user_request") or "(no request)"
    last = session.get("last_user_message")
    meta = f"{age:<10} {str(session.get('session_id', ''))[:8]}  {turns:>3} turn{'s' if turns != 1 else ' '}  "
    room = max(20, width - len(meta) - 4)
    summary = _one_line(request, room)
    if last and last != request and len(summary) < room - 10:
        summary += f"{R.GREY} → {_one_line(last, room - len(summary) - 3)}"
    pointer = f"{R.TerminalUI.PRIMARY}❯{R.RESET} " if selected else "  "
    body = f"{R.BOLD}{summary}{R.RESET}" if selected else summary
    return f"{pointer}{R.GREY}{meta}{R.RESET}{body}{R.RESET}"


class SessionPicker:
    """
    Keyboard-driven list of sessions.

    This class manages the interactive display and selection process for available sessions.
    The ``run()`` method blocks until a session is selected or the picker is cancelled.
    """

    def __init__(self, sessions: List[Dict[str, Any]]):
        """
        Initializes the SessionPicker.

        Args:
            sessions: The list of all session dictionaries to display.
        """
        self.sessions = sessions
        self.query = ""
        self.index = 0
        self.app = self._build()

    @property
    def visible(self) -> List[Dict[str, Any]]:
        """
        Returns the list of sessions currently matching the filter query.

        Returns:
            A filtered list of session dictionaries.
        """
        return filter_sessions(self.sessions, self.query)

    def _text(self):
        """
        Generates the formatted text content for the UI window based on the current state.

        Returns:
            A string formatted with ANSI codes representing the entire picker view.
        """
        rows = self.visible
        try:
            width = self.app.output.get_size().columns
        except Exception:
            width = 100
        lines = [_t("help.resume_session", BOLD=R.BOLD, RESET=R.RESET, GREY=R.GREY)]
        if self.query:
            lines.append(_t("help.filter_sessions", GREY=R.GREY, RESET=R.RESET, query=self.query))
        if not rows:
            lines.append(("  " + _t("help.no_sessions", GREY=R.GREY, RESET=R.RESET)))
            return ANSI("\n".join(lines))

        self.index = max(0, min(self.index, len(rows) - 1))
        start = max(0, min(self.index - VISIBLE_ROWS // 2, len(rows) - VISIBLE_ROWS))
        end = min(len(rows), start + VISIBLE_ROWS)
        if start > 0:
            lines.append(("  " + _t("help.more_sessions_up", GREY=R.GREY, start=start, RESET=R.RESET)))
        now = time.time()
        for i in range(start, end):
            lines.append(render_session_row(rows[i], i == self.index, width, now))
        if end < len(rows):
            lines.append(("  " + _t("help.more_sessions_down", GREY=R.GREY, end=len(rows) - end, RESET=R.RESET)))
        return ANSI("\n".join(lines))

    def _build(self) -> Application:
        """
        Constructs and configures the prompt_toolkit Application instance.

        Returns:
            The configured prompt_toolkit Application object.
        """
        kb = KeyBindings()

        @kb.add("up")
        @kb.add("c-p")
        def _up(event):
            """Moves the selection index up by one."""
            self.index = max(0, self.index - 1)

        @kb.add("down")
        @kb.add("c-n")
        def _down(event):
            """Moves the selection index down by one."""
            self.index = min(max(0, len(self.visible) - 1), self.index + 1)

        @kb.add("pageup")
        def _pgup(event):
            """Moves the selection index up by VISIBLE_ROWS."""
            self.index = max(0, self.index - VISIBLE_ROWS)

        @kb.add("pagedown")
        def _pgdn(event):
            """Moves the selection index down by VISIBLE_ROWS."""
            self.index = min(max(0, len(self.visible) - 1), self.index + VISIBLE_ROWS)

        @kb.add("enter")
        def _enter(event):
            """
            Exits the application, returning the session_id of the currently selected row.
            """
            rows = self.visible
            event.app.exit(result=rows[self.index]["session_id"] if rows else None)

        @kb.add("escape", eager=True)
        @kb.add("c-c")
        @kb.add("c-d")
        def _cancel(event):
            """
            Exits the application, returning None, effectively cancelling the selection.
            """
            event.app.exit(result=None)

        @kb.add("backspace")
        def _backspace(event):
            """
            Removes the last character from the search query and resets the index.
            """
            self.query = self.query[:-1]
            self.index = 0

        @kb.add("<any>")
        def _type(event):
            """
            Appends a printable character to the search query and resets the index.
            """
            char = event.data
            if char and char.isprintable() and len(char) == 1:
                self.query += char
                self.index = 0

        return Application(
            layout=Layout(HSplit([Window(FormattedTextControl(self._text), dont_extend_height=True, wrap_lines=False)])),
            key_bindings=kb,
            full_screen=False,
            erase_when_done=True,
            mouse_support=False,
        )

    def run(self) -> Optional[str]:
        """
        Runs the interactive session picker application.

        Returns:
            The session ID (str) if a session is selected, or None if cancelled.
        """
        return self.app.run()


def pick_session(sessions: List[Dict[str, Any]]) -> Optional[str]:
    """
    Displays the session picker interface to the user.

    Args:
        sessions: A list of all available session dictionaries.

    Returns:
        The session ID (str) of the selected session, or None if the user cancels or no sessions are provided.
    """
    if not sessions:
        return None
    return SessionPicker(sessions).run()


def resolve_session_id(sessions: List[Dict[str, Any]], query: str) -> Optional[str]:
    """
    Resolves a session ID based on an exact match or a unique prefix match.

    Args:
        sessions: The list of all session dictionaries.
        query: The ID or prefix to resolve.

    Returns:
        The session ID (str) if it is uniquely found, or None if no match is found.

    Raises:
        ValueError: If the query matches more than one session ID (ambiguous).
    """
    ids = [str(s.get("session_id", "")) for s in sessions]
    if query in ids:
        return query
    matches = [i for i in ids if i.startswith(query)]
    if len(matches) > 1:
        raise ValueError(_t("error.session_ambiguous", query=query, matches=len(matches)))
    return matches[0] if matches else None