"""
The pinned header of the full-screen chat: session details, a small animated robot and a line
from the bot that follows what is going on (greeting, tips, current task, approval needed, done).

Everything is computed from the current time and a ``HeaderStatus`` snapshot, so a frame is a
pure function and the UI only has to redraw (it already does every 100 ms).
"""

import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, List, Optional, Sequence, Tuple

from ai.agents.chat_ui.renderer import (BOLD, CARD_BORDER, CYAN, GREEN, GREY, RED, RESET, _truncate,
                                        format_duration, visible_len)
from ai.agents.terminal_ui import TerminalUI
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string from the LocaleService using the provided key and keyword arguments.

    :param key: The localization key (e.g., "help.greeting_1").
    :param kwargs: Keyword arguments to format the string (e.g., permission_tool="tool_name").
    :return: The localized string.
    """
    return LocaleService.get_instance().get(f"agents.chat_ui.header.{key}", **kwargs)


IDLE, BUSY, PERMISSION, DONE, ERROR = "idle", "busy", "permission", "done", "error"

FULL_HEIGHT = 8     # rows of the full header (card with the robot)
COMPACT_HEIGHT = 1  # one line, for short terminals
MIN_ROWS_FOR_FULL = 20
ROBOT_MIN_INNER = 56
TYPE_SPEED = 45       # characters per second of the typewriter effect
DONE_SECONDS = 8      # how long the end-of-turn message stays
TIP_SECONDS = 9
GREETING_SECONDS = 12

ROBOT = [
    "    {a}    ",
    " ╭──┴──╮ ",
    " │{eyes}│ ",
    " │{mouth}│ ",
    " ╰─┬─┬─╯ ",
    "╭──┴─┴──╮",
]
ROBOT_WIDTH = 9

GREETINGS = [_t("help.greeting_1"), _t("help.greeting_2"), _t("help.greeting_3"),
             _t("help.greeting_4")]
TIPS = [
    _t("help.tip_1"),
    _t("help.tip_2"),
    _t("help.tip_3"),
    _t("help.tip_4"),
    _t("help.tip_5"),
    _t("help.tip_6"),
    _t("help.tip_7"),
    _t("help.tip_8"),
]


@dataclass
class HeaderStatus:
    """
    Represents a snapshot of the current state of the chat session that the header reacts to.
    """
    busy: bool = False
    phase: str = ""
    task: str = ""
    agent: str = ""
    permission_tool: Optional[str] = None
    loading: Optional[str] = None       # model being loaded
    compacting: bool = False
    turn_reason: Optional[str] = None   # how the last turn ended
    turn_ended: float = 0.0             # monotonic time it ended
    turn_elapsed: float = 0.0
    turn_steps: int = 0


def greeting_for(hour: int) -> str:
    """
    Determines the appropriate greeting based on the current hour of the day.

    :param hour: The current hour (0-23).
    :return: The localized greeting string for the time of day.
    """
    if 5 <= hour < 12:
        return _t("help.greeting_morning")
    if 12 <= hour < 19:
        return _t("help.greeting_afternoon")
    return _t("help.greeting_evening")


# ---------------------------------------------------------------- robot

def robot_face(mood: str, t: float) -> Tuple[str, str, str, str]:
    """
    Calculates the visual components (antenna, eyes, mouth, color) for the robot based on its mood and current time.

    :param mood: The current state mood (e.g., BUSY, DONE, IDLE).
    :param t: The current time in seconds, used for animation timing.
    :return: A tuple containing (antenna_symbol, eyes_string, mouth_string, color_code).
    """
    color = TerminalUI.PRIMARY
    antenna = "╷"
    mouth = " ╶─╴ "
    if mood == BUSY:
        eyes = ["◉ ◉  ", " ◉ ◉ ", "  ◉ ◉", " ◉ ◉ "][int(t * 2.5) % 4]
        mouth = [" ╶─╴ ", " ─── "][int(t * 2.5) % 2]
        antenna = ["·", "•", "●", "•"][int(t * 5) % 4]
    elif mood == PERMISSION:
        color = TerminalUI.WARN
        eyes = " ? ? "
        antenna = "!" if int(t * 2) % 2 == 0 else "╷"
    elif mood == ERROR:
        color = RED
        eyes = " × × "
        mouth = " ╭─╮ "
    elif mood == DONE:
        eyes = " ^ ^ "
        mouth = " ╰─╯ "
    else:
        phase = t % 8
        if phase < 0.18:
            eyes = " ─ ─ "          # blink
        elif 3.0 <= phase < 3.8:
            eyes = "◉ ◉  "          # glance left
        elif 3.8 <= phase < 4.6:
            eyes = "  ◉ ◉"          # glance right
        else:
            eyes = " ◉ ◉ "
        antenna = "╷" if int(t) % 2 == 0 else "╵"
    return antenna, eyes, mouth, color


def robot_rows(mood: str, t: float) -> List[str]:
    """
    Generates the list of strings representing the full robot art for the header.

    :param mood: The current state mood.
    :param t: The current time in seconds for animation.
    :return: A list of strings, where each string is a line of the robot art.
    """
    antenna, eyes, mouth, color = robot_face(mood, t)
    eye_color = {PERMISSION: TerminalUI.WARN, ERROR: RED, DONE: GREEN}.get(mood, CYAN)
    painted_eyes = "".join(f"{eye_color}{c}{color}" if c not in " " else c for c in eyes)
    tip = f"{eye_color if mood in (BUSY, PERMISSION) else color}{antenna}{color}"
    rows = []
    for line in ROBOT:
        line = line.replace("{a}", tip).replace("{eyes}", painted_eyes).replace("{mouth}", mouth)
        rows.append(f"{color}{line}{RESET}")
    return rows


def mini_face(mood: str, t: float) -> str:
    """
    Generates the simplified, three-cell robot face for the compact header view.

    :param mood: The current state mood.
    :param t: The current time in seconds for animation.
    :return: A string representing the mini robot face.
    """
    _, eyes, _, color = robot_face(mood, t)
    eye = eyes.strip()[0] if eyes.strip() else "◉"
    return f"{color}[{eye}{eye}]{RESET}"


# ---------------------------------------------------------------- header

class Header:
    """
    Manages the state and rendering logic for the chat header. It tracks timing information
    (like typewriter progress and idle duration) between frames to ensure smooth, animated updates.
    """

    def __init__(self, title: str, clock: Callable[[], float] = time.monotonic,
                 now: Callable[[], datetime] = datetime.now, seed: Optional[int] = None):
        """
        Initializes the Header instance.

        :param title: The primary title displayed in the header.
        :param clock: A callable function to get the current monotonic time. Defaults to time.monotonic.
        :param now: A callable function to get the current datetime. Defaults to datetime.now.
        :param seed: Optional seed for the random number generator used for greetings/tips.
        """
        self.title = title
        self.clock = clock
        rng = random.Random(seed)
        self.started = clock()
        self.greeting = f"{greeting_for(now().hour)} {rng.choice(GREETINGS)}"
        self.tips = TIPS[:]
        rng.shuffle(self.tips)
        self._text = ""
        self._since = self.started
        self._idle_since = self.started
        self._was_idle = True

    # -------------------------------------------------------- what to say

    def mood_and_message(self, status: HeaderStatus, t: Optional[float] = None) -> Tuple[str, str]:
        """
        Determines the current mood (IDLE, BUSY, etc.) and the corresponding message text
        based on the provided HeaderStatus snapshot and current time.

        :param status: The HeaderStatus snapshot.
        :param t: Optional current time; if None, self.clock() is used.
        :return: A tuple containing (mood_string, message_string).
        """
        t = self.clock() if t is None else t
        if status.permission_tool:
            return PERMISSION, _t("error.permission_required", permission_tool=status.permission_tool)
        if status.loading:
            return BUSY, _t("status.loading", loading=status.loading)
        if status.compacting:
            return BUSY, _t("status.compacting")
        if status.busy:
            self._was_idle = False
            if status.phase.startswith("running "):
                return BUSY, _t("status.running", status=status.phase[len('running '):])
            if status.task:
                return BUSY, status.task
            return BUSY, _t("status.thinking") if status.phase in ("", "thinking", "starting") else f"{status.phase.capitalize()}..."

        if not self._was_idle:
            self._was_idle = True
            self._idle_since = t
        if status.turn_reason and t - status.turn_ended < DONE_SECONDS:
            if status.turn_reason in ("cancelled", "interrupted"):
                return IDLE, _t("status.turn_cancelled")
            if status.turn_reason == "error":
                return ERROR, _t("error.turn_failed")
            steps = (" " + _t("status.turn_steps_info", turn_steps=status.turn_steps, status='s' if status.turn_steps != 1 else '')) if status.turn_steps else ""
            return DONE, _t("status.turn_complete", status=format_duration(status.turn_elapsed), steps=steps)

        idle_for = t - self._idle_since
        first = self.greeting if status.turn_reason is None else _t("help.idle_after_turn")
        if idle_for < GREETING_SECONDS:
            return IDLE, first
        index = int((idle_for - GREETING_SECONDS) // TIP_SECONDS)
        return IDLE, self.tips[index % len(self.tips)]

    def _typed(self, text: str, t: float) -> str:
        """
        Calculates the portion of the given text that should appear as if being typed out.
        If the text changes, the typing progress resets.

        :param text: The full message text.
        :param t: The current time in seconds.
        :return: The string representing the currently typed portion of the text.
        """
        if text != self._text:
            self._text = text
            self._since = t
        count = int((t - self._since) * TYPE_SPEED)
        return text if count >= len(text) else text[:count]

    # -------------------------------------------------------- drawing

    def height(self, rows: int) -> int:
        """
        Determines the required height of the header based on the available terminal rows.

        :param rows: The total number of rows available in the terminal.
        :return: FULL_HEIGHT if enough rows are available, otherwise COMPACT_HEIGHT.
        """
        return FULL_HEIGHT if rows >= MIN_ROWS_FOR_FULL else COMPACT_HEIGHT

    def render(self, width: int, rows: int, info: Sequence[Tuple[str, str]], status: HeaderStatus,
               animate: bool = True) -> str:
        """
        Renders the entire header content for the given terminal dimensions and status.

        :param width: The width of the terminal.
        :param rows: The height of the terminal.
        :param info: A sequence of (label, value) tuples for displaying status details.
        :param status: The HeaderStatus snapshot to base the content on.
        :param animate: If True, the message is typed out over time; if False, the full message is shown instantly.
        :return: A multi-line string representing the rendered header.
        """
        t = self.clock()
        mood, message = self.mood_and_message(status, t)
        if animate:
            typed = self._typed(message, t)
        else:
            typed = self._text = message
            t = 0.5  # eyes open, antenna up
        if self.height(rows) == COMPACT_HEIGHT:
            return self._compact(width, info, mood, typed, t)
        return self._full(width, info, mood, typed, t)

    def _title(self) -> str:
        """
        Generates the standardized title bar string for the header.

        :return: The formatted title string.
        """
        return f" {TerminalUI.PRIMARY}✻{RESET} {BOLD}JARVIS{RESET} {GREY}{self.title}{RESET} "

    def _full(self, width: int, info, mood: str, typed: str, t: float) -> str:
        """
        Renders the header in its full, multi-line format.

        :param width: Terminal width.
        :param info: Status information tuples.
        :param mood: Current mood string.
        :param typed: The message currently being displayed (typed or full).
        :param t: Current time for animation.
        :return: The full header string.
        """
        inner = max(20, width - 2)
        with_robot = inner >= ROBOT_MIN_INNER
        text_width = inner - (ROBOT_WIDTH + 4 if with_robot else 0)
        label_width = max((len(label) for label, _ in info), default=0) + 2
        lines = [""]
        for label, value in list(info)[:4]:
            lines.append(f"  {GREY}{label.ljust(label_width)}{RESET}{_truncate(str(value), max(4, text_width - label_width - 3))}")
        while len(lines) < 5:
            lines.append("")
        bubble_color = {PERMISSION: TerminalUI.WARN, ERROR: RED, DONE: GREEN}.get(mood, TerminalUI.TEXT)
        cursor = f"{GREY}▏{RESET}" if len(typed) < len(self._text) else ""
        lines.append(f"  {TerminalUI.PRIMARY}›{RESET} {bubble_color}{_truncate(typed, max(4, text_width - 5))}{RESET}{cursor}")
        if with_robot:
            lines = [line + " " * max(0, inner - visible_len(line) - ROBOT_WIDTH - 3) + art + "   "
                     for line, art in zip(lines, robot_rows(mood, t))]
        title = self._title()
        border = TerminalUI.WARN if mood == PERMISSION else CARD_BORDER
        top = f"{border}╭─{RESET}{title}{border}{'─' * max(0, inner - 1 - visible_len(title))}╮{RESET}"
        body = [f"{border}│{RESET}{line}{' ' * max(0, inner - visible_len(line))}{border}│{RESET}" for line in lines]
        bottom = f"{border}╰{'─' * inner}╯{RESET}"
        return "\n".join([top, *body, bottom])

    def _compact(self, width: int, info, mood: str, typed: str, t: float) -> str:
        """
        Renders the header in its compact, single-line format.

        :param width: Terminal width.
        :param info: Status information tuples.
        :param mood: Current mood string.
        :param typed: The message currently being displayed (typed or full).
        :param t: Current time for animation.
        :return: The compact header string.
        """
        details = " · ".join(str(value) for _, value in list(info)[:3])
        head = f"{TerminalUI.PRIMARY}✻{RESET} {BOLD}JARVIS{RESET} {GREY}{self.title} · {details}{RESET}"
        face = mini_face(mood, t)
        room = max(0, width - visible_len(head) - 8)
        return f"{head}  {face} {_truncate(typed, room)}" if room > 8 else f"{face} {_truncate(typed, width - 6)}"