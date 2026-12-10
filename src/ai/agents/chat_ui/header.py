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
    """What the header reacts to (a snapshot taken by the app at each frame)."""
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
    if 5 <= hour < 12:
        return _t("help.greeting_morning")
    if 12 <= hour < 19:
        return _t("help.greeting_afternoon")
    return _t("help.greeting_evening")


# ---------------------------------------------------------------- robot

def robot_face(mood: str, t: float) -> Tuple[str, str, str, str]:
    """(antenna, eyes, mouth, color) for ``mood`` at time ``t`` (seconds)."""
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
    """The robot in three cells, for the compact header."""
    _, eyes, _, color = robot_face(mood, t)
    eye = eyes.strip()[0] if eyes.strip() else "◉"
    return f"{color}[{eye}{eye}]{RESET}"


# ---------------------------------------------------------------- header

class Header:
    """Keeps the timing state of the header (typewriter, rotation) between frames."""

    def __init__(self, title: str, clock: Callable[[], float] = time.monotonic,
                 now: Callable[[], datetime] = datetime.now, seed: Optional[int] = None):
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
            return BUSY, _t("status.thinking") if status.phase in ("", "thinking", "starting") else f"{status.phase.capitalize()}…"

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
        """The part of ``text`` already typed out (restarts when the text changes)."""
        if text != self._text:
            self._text = text
            self._since = t
        count = int((t - self._since) * TYPE_SPEED)
        return text if count >= len(text) else text[:count]

    # -------------------------------------------------------- drawing

    def height(self, rows: int) -> int:
        return FULL_HEIGHT if rows >= MIN_ROWS_FOR_FULL else COMPACT_HEIGHT

    def render(self, width: int, rows: int, info: Sequence[Tuple[str, str]], status: HeaderStatus,
               animate: bool = True) -> str:
        """
        The header for a ``width`` x ``rows`` terminal; ``info`` is (label, value) pairs.
        ``animate=False`` draws a still frame with the whole message (printed once, not redrawn).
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
        return f" {TerminalUI.PRIMARY}✻{RESET} {BOLD}JARVIS{RESET} {GREY}{self.title}{RESET} "

    def _full(self, width: int, info, mood: str, typed: str, t: float) -> str:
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
        details = " · ".join(str(value) for _, value in list(info)[:3])
        head = f"{TerminalUI.PRIMARY}✻{RESET} {BOLD}JARVIS{RESET} {GREY}{self.title} · {details}{RESET}"
        face = mini_face(mood, t)
        room = max(0, width - visible_len(head) - 8)
        return f"{head}  {face} {_truncate(typed, room)}" if room > 8 else f"{face} {_truncate(typed, width - 6)}"
