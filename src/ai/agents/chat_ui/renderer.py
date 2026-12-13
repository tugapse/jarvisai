"""Pure rendering helpers for the agent chat UI.

Everything here returns ANSI strings so it can be printed through
prompt_toolkit's ``patch_stdout(raw=True)`` from any thread, and unit-tested
without a terminal.
"""

import json
import os
import re
import shutil
import textwrap
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

from ai.agents.agent_io import AgentEvent, AgentEventType
from ai.agents.terminal_ui import TerminalUI
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a key from the LocaleService.

    :param key: The translation key.
    :param kwargs: Keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"agents.chat_ui.renderer.{key}", **kwargs)


RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
RED = "\033[38;5;167m"
GREEN = "\033[38;5;108m"
CYAN = "\033[38;5;110m"
GREY = "\033[38;5;245m"
USER_BG = "\033[48;5;236m"

BULLET = "⏺"
ELBOW = "⎿"
SPINNER_FRAMES = ["✻", "✼", "✽", "✾", "✿", "❀", "✿", "✾", "✽", "✼"]

MAX_ARG_LEN = 70
MAX_RESULT_LEN = 100


@dataclass
class LiveState:
    """
    Mutable state shown in the live (non-committed) part of the UI.

    This class tracks real-time metrics during an agent's execution turn.
    """
    busy: bool = False
    cancelling: bool = False
    agent: str = ""
    task: str = ""
    phase: str = ""
    iteration: int = 0
    max_iterations: int = 0
    tool: str = ""               # tool currently running, with its argument summary
    tokens: int = 0              # tokens in the current model call
    turn_tokens: int = 0         # tokens in the whole turn
    turn_steps: int = 0
    turn_started: float = 0.0
    context_pressure: Optional[float] = None
    queued: list = field(default_factory=list)

    def start_turn(self):
        """
        Resets and initializes the state for a new agent turn.
        Sets busy status to True and records the start time.
        """
        self.busy = True
        self.cancelling = False
        self.tokens = 0
        self.turn_tokens = 0
        self.turn_steps = 0
        self.phase = "starting"
        self.turn_started = time.monotonic()

    def elapsed(self) -> float:
        """
        Calculates the time elapsed since the turn started.

        :return: The elapsed time in seconds.
        """
        return time.monotonic() - self.turn_started if self.turn_started else 0.0


# ---------------------------------------------------------------- helpers

def _truncate(text: str, limit: int) -> str:
    """
    Truncates a string to a specified limit, ensuring it ends with '...' if cut short.

    :param text: The input string to truncate.
    :param limit: The maximum allowed length.
    :return: The truncated string.
    """
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "..."


def _indent(text: str, prefix: str = "  ") -> str:
    """
    Indents every line of a given text string using a specified prefix.

    :param text: The text to indent.
    :param prefix: The string to prepend to each line (default is two spaces).
    :return: The indented string.
    """
    lines = str(text).rstrip().splitlines() or [""]
    return "\n".join(prefix + line if line else line for line in lines)


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def visible_len(text: str) -> int:
    """
    Calculates the visible length of a string by stripping out ANSI escape codes.

    :param text: The string potentially containing ANSI codes.
    :return: The length of the string without formatting codes.
    """
    return len(_ANSI_RE.sub("", text))


def terminal_width(default: int = 100) -> int:
    """
    Determines the current width of the terminal window.

    Falls back to a default value if terminal size detection fails.

    :param default: The default width to use if detection fails.
    :return: The detected or default terminal width.
    """
    try:
        return max(40, shutil.get_terminal_size((default, 24)).columns)
    except Exception:
        return default


def _display_path(text: str) -> str:
    """
    Formats file paths for display, replacing internal markers and expanding user home directory.

    Replaces '@ROOT/' with nothing and expands '~' to the actual home path.

    :param text: The path string.
    :return: The display-friendly path string.
    """
    return str(text).replace("@ROOT/", "").replace(os.path.expanduser("~") + os.sep, "~" + os.sep)


def format_tokens(count: int) -> str:
    """
    Formats a token count into a human-readable string (e.g., 1.2k).

    :param count: The number of tokens.
    :return: The formatted string.
    """
    return f"{count / 1000:.1f}k" if count >= 1000 else str(count)


def format_duration(seconds: float) -> str:
    """
    Formats a duration in seconds into a human-readable string (e.g., 5m 30s).

    :param seconds: The duration in seconds.
    :return: The formatted duration string.
    """
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m {seconds % 60:02d}s"


_PAYLOAD_KEYS = {"content", "search", "replace", "text", "data", "body"}


def summarize_params(tool: str, params: Dict[str, Any]) -> str:
    """
    Generates a concise, one-line summary of a tool call's arguments.

    Prioritizes specific keys (command, path, etc.) for a cleaner summary.

    :param tool: The name of the tool being called.
    :param params: A dictionary containing the tool's parameters.
    :return: A string summarizing the parameters, or an empty string if none are present.
    """
    if not isinstance(params, dict) or not params:
        return ""
    if "command" in params:
        return _truncate(params["command"], MAX_ARG_LEN)
    for key in ("path", "file_path", "pattern", "query", "url"):
        if key in params and params[key]:
            extra = len([k for k in params if k not in _PAYLOAD_KEYS]) - 1
            main = _truncate(_display_path(params[key]), MAX_ARG_LEN)
            return main if extra <= 0 or key != "path" else f"{main}, +{extra}"
    parts = []
    for key, value in params.items():
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}={value}")
    return _truncate(", ".join(parts), MAX_ARG_LEN)


_ERROR_LINE_RE = re.compile(r"\b(fatal|error|erro|failed|not found|denied|no such)\b", re.IGNORECASE)


def _key_error_line(stderr: Any) -> str:
    """
    Extracts the most relevant error line from a stream of stderr output.

    It searches for keywords indicating failure and returns the first match; otherwise, it returns the last line.

    :param stderr: The stderr output (can be any type convertible to string).
    :return: The identified error line, or an empty string.
    """
    lines = [line.strip() for line in str(stderr or "").splitlines() if line.strip()]
    if not lines:
        return ""
    for line in lines:
        if _ERROR_LINE_RE.search(line):
            return line
    return lines[-1]


def summarize_result(result: Any) -> Tuple[bool, str]:
    """
    Analyzes a tool execution result to determine success and generate a short summary.

    :param result: The result object from the tool execution.
    :return: A tuple containing (success_status: bool, summary_string: str).
    """
    if not isinstance(result, dict):
        return True, _truncate(result, MAX_RESULT_LEN)

    status = str(result.get("status", "SUCCESS")).upper()
    ok = status in ("SUCCESS", "OK")

    if not ok:
        detail = (result.get("error") or result.get("message") or _key_error_line(result.get("stderr"))
                  or result.get("result") or result.get("stdout") or "")
        if not detail and result.get("returncode") not in (None, 0):
            detail = _t("error.exit_code", result=result['returncode'])
        return False, f"{status}" + (f" · {_truncate(detail, MAX_RESULT_LEN)}" if detail else "")

    payload = None
    for key in ("result", "content", "output", "stdout", "summary", "message", "data"):
        if result.get(key) not in (None, ""):
            payload = result[key]
            break
    if payload is None:
        return True, ""  # a green bullet already says it worked

    if isinstance(payload, (list, tuple)):
        return True, f"{len(payload)} items"
    if isinstance(payload, dict):
        return True, f"{len(payload)} fields"
    text = str(payload)
    lines = text.count("\n") + 1
    if lines > 1:
        return True, f"{lines} lines"
    return True, _truncate(text, MAX_RESULT_LEN)


# ---------------------------------------------------------------- committed output
#
# Visual language:
#   user message   full-width shaded block           (what you said)
#   step header    ✻ title · phase                   (what the agent set out to do)
#     narration    dim, indented under the step      (what it says while working)
#     ⏺ tool(args) → result, one line, indented      (what it did)
#   answer         ⏺ text, bright, spaced            (what it tells you)
#   turn summary   ✻ Done in ... closes the turn

def render_user_message(text: str, width: Optional[int] = None) -> str:
    """
    Renders a user's message in a shaded, full-width block format.

    :param text: The user's message content.
    :param width: Optional maximum width for rendering.
    :return: The formatted ANSI string for the user message.
    """
    width = (width or terminal_width()) - 1  # never touch the last column (avoids a double wrap)
    rows = []
    for i, line in enumerate(text.rstrip().splitlines() or [""]):
        wrapped = textwrap.wrap(line, width - 4, replace_whitespace=False, drop_whitespace=False) or [""]
        for j, part in enumerate(wrapped):
            marker = f"{GREY}>{RESET}{USER_BG}" if i == 0 and j == 0 else " "
            pad = " " * max(0, width - 3 - len(part))
            rows.append(f"{USER_BG} {marker} {BOLD}{part}{RESET}{USER_BG}{pad}{RESET}")
    return "\n" + "\n".join(rows)


def render_message(text: str, narration: bool = False, width: Optional[int] = None) -> str:
    """
    Renders an agent's message, either as a narrative under a step or as a final, spaced answer.

    :param text: The agent's message content (often Markdown).
    :param narration: If True, renders the text as dim narration under the current step.
    :param width: Optional maximum width for rendering.
    :return: The formatted ANSI string for the agent message.
    """
    from ai.agents.chat_ui.markdown import render_markdown

    width = (width or terminal_width()) - 1
    if narration:
        lines = render_markdown(text.strip(), width - 2, base=GREY)
        return "\n".join(f"  {line}" if line else "" for line in lines)
    lines = render_markdown(text.strip(), width - 2)
    head = f"\n{TerminalUI.TEXT}{BULLET}{RESET} {lines[0]}"
    return head + "".join(f"\n  {line}" if line else "\n" for line in lines[1:])


def render_tool_line(tool: str, params: Dict[str, Any], result: Any = None, has_result: bool = False) -> str:
    """
    Renders a single line representing a tool call and its result.

    If has_result is False, it shows the call pending. If True, it shows the result summary.

    :param tool: The name of the tool.
    :param params: The parameters passed to the tool.
    :param result: The result object from the tool execution.
    :param has_result: Flag indicating if the result is available.
    :return: The formatted ANSI string for the tool line(s).
    """
    args = summarize_params(tool, params or {})
    call = f"{BOLD}{tool}{RESET}{GREY}({args}){RESET}" if args else f"{BOLD}{tool}{RESET}"
    if not has_result:
        return f"  {GREEN}{BULLET}{RESET} {call}"
    ok, summary = summarize_result(result)
    if ok:
        tail = f" {GREY}→ {summary}{RESET}" if summary else ""
        return f"  {GREEN}{BULLET}{RESET} {call}{tail}"
    return f"  {RED}{BULLET}{RESET} {call}\n    {GREY}{ELBOW}{RESET}  {RED}{summary}{RESET}"


def render_event(event: AgentEvent) -> Optional[str]:
    """
    Converts a raw AgentEvent into a committed output string suitable for the transcript.

    Returns None if the event is only relevant for live display (e.g., STATUS, LLM_REQUEST).

    :param event: The AgentEvent to render.
    :return: The formatted ANSI string, or None.
    """
    t = event.type
    if t == AgentEventType.MESSAGE:
        return render_message(event.text, narration=bool(event.data.get("narration")))
    if t == AgentEventType.THOUGHT:
        return f"{GREY}{ITALIC}{_indent('∴ ' + event.text.strip(), '  ')}{RESET}"
    if t == AgentEventType.QUESTION:
        return f"\n{CYAN}? {event.text.strip()}{RESET}"
    if t == AgentEventType.TOOL_CALL:
        return render_tool_line(event.data.get("tool", "?"), event.data.get("params", {}))
    if t == AgentEventType.TOOL_RESULT:
        tool = event.data.get("tool", "?")
        result = event.data.get("result")
        status = result.get("status", "") if isinstance(result, dict) else ""
        if status in ("DENIED", "UNAUTHORIZED", "NEEDS_APPROVAL"):
            # Refused calls never produced a TOOL_CALL line, so name the tool.
            return render_tool_line(tool, event.data.get("params", {}), result, has_result=True)
        ok, summary = summarize_result(result)
        if ok and not summary:
            return None
        return f"    {GREY}{ELBOW}{RESET}  {GREY if ok else RED}{summary}{RESET}"
    if t == AgentEventType.INFO:
        if event.text == "Pipeline execution finished.":
            return None  # the turn summary covers this
        return f"{GREY}  · {event.text}{RESET}"
    if t == AgentEventType.ERROR:
        return f"{RED}✗ {event.text}{RESET}"
    if t == AgentEventType.HEADER:
        if event.data.get("resumed") is not None:
            return None  # session start/resume headers are noise in chat mode
        subtitle = event.data.get("subtitle", "")
        return f"\n{RED}── {event.text}{(' · ' + subtitle) if subtitle else ''}{RESET}"
    return None  # STATUS / LLM_REQUEST are live-only


def render_status_line(agent: str, status: str, phase: str = "") -> str:
    """
    Renders the step header showing the agent's current status.

    :param agent: The name of the agent.
    :param status: The primary status text.
    :param phase: An optional phase descriptor.
    :return: The formatted ANSI string for the status line.
    """
    phase_txt = f"  {GREY}· {phase}{RESET}" if phase else ""
    return f"\n{TerminalUI.PRIMARY}✻{RESET} {TerminalUI.TEXT}{status.strip()}{RESET}{phase_txt}"


def _same_text_key(text: str) -> str:
    """
    Normalizes text by removing case, spacing variations, and trailing punctuation
    to allow for robust comparison of text content.

    :param text: The input text.
    :return: The normalized string.
    """
    return " ".join(str(text or "").lower().split()).rstrip("....!: ")


class TranscriptFormatter:
    """
    Groups the event stream into logical steps for the chat transcript.

    It manages the state of pending tool calls to ensure that a tool call and its
    result are displayed on the same line in the transcript.
    """

    def __init__(self):
        """Initializes the formatter state."""
        self._pending: Optional[Tuple[str, Dict[str, Any]]] = None
        self._phase = ""
        self._step = ""

    def reset(self) -> None:
        """Resets the internal state of the formatter for a new transcript session."""
        self._pending = None
        self._phase = ""
        self._step = ""

    def flush(self) -> Optional[str]:
        """
        Processes any pending tool call that has not yet been resolved.

        If a tool call is pending, this method renders it as a line and clears the pending state.

        :return: The rendered tool line, or None if nothing is pending.
        """
        if self._pending is None:
            return None
        tool, params = self._pending
        self._pending = None
        return render_tool_line(tool, params)

    def status(self, agent: str, text: str, phase: str = "") -> str:
        """
        Generates the output for a status update, handling pending tool calls first.

        :param agent: The agent's name.
        :param text: The status message text.
        :param phase: The current operational phase.
        :return: The combined string of the flushed tool call (if any) and the status line.
        """
        # The phase is shown when it changes, not repeated on every step.
        shown = phase if phase and phase != self._phase else ""
        self._phase = phase or self._phase
        self._step = _same_text_key(text)
        return self._join(self.flush(), render_status_line(agent, text, shown))

    def feed(self, event: AgentEvent) -> Optional[str]:
        """
        Processes a single AgentEvent and returns the resulting committed transcript output.

        Handles tool call queuing and result matching to maintain transcript integrity.

        :param event: The AgentEvent to process.
        :return: The formatted ANSI string, or None if the event is live-only or results in no output.
        """
        t = event.type
        if t == AgentEventType.TOOL_CALL:
            held = self.flush()
            self._pending = (event.data.get("tool", "?"), event.data.get("params", {}) or {})
            return held
        if t == AgentEventType.TOOL_RESULT and self._pending and self._pending[0] == event.data.get("tool", "?"):
            tool, params = self._pending
            self._pending = None
            return render_tool_line(tool, params, event.data.get("result"), has_result=True)
        if (t == AgentEventType.MESSAGE and event.data.get("narration") and self._step
                and _same_text_key(event.text) == self._step):
            return self.flush()  # says the same as the step header above it
        text = render_event(event)
        if text is None:
            return None
        return self._join(self.flush(), text)

    @staticmethod
    def _join(first: Optional[str], second: Optional[str]) -> Optional[str]:
        """
        Combines two optional output strings, ensuring only non-None parts are joined by newlines.

        :param first: The first optional string.
        :param second: The second optional string.
        :return: The combined string, or None.
        """
        parts = [p for p in (first, second) if p]
        return "\n".join(parts) if parts else None


def render_turn_summary(reason: str, state: LiveState, width: Optional[int] = None) -> str:
    """
    Generates the final summary line that closes an agent turn.

    It displays statistics (duration, steps, tokens) and a status label based on the turn's outcome reason.

    :param reason: A string describing why the turn ended (e.g., "done", "cancelled").
    :param state: The LiveState object containing turn metrics.
    :param width: Optional maximum width for rendering.
    :return: The formatted ANSI string for the turn summary.
    """
    stats = _t("status.turn_summary_stats", state=format_duration(state.elapsed()), turn_steps=state.turn_steps, state1='s' if state.turn_steps != 1 else '', state2=format_tokens(state.turn_tokens))
    labels = {
        "cancelled": (RED, _t("error.interrupted")),
        "awaiting_user": (CYAN, _t("status.waiting_for_reply")),
        "error": (RED, _t("error.turn_ended_with_error")),
        "api_error": (RED, _t("error.model_api_unavailable")),
        "max_iterations": (RED, _t("error.iteration_budget_exhausted")),
    }
    color, label = labels.get(reason, (GREEN, _t("status.turn_summary_done")))
    sep = " · " if reason in labels else " "      # "✓ Done in 12s": the label runs into the stats
    text = f" {color}{label}{RESET}{GREY}{sep}{stats} "
    width = min((width or terminal_width()) - 1, 100)
    rule = "─" * max(3, width - 3 - visible_len(text))
    return f"\n{GREY}──{text}{rule}{RESET}"


ROBOT_ART = [
    "    ╷    ",
    " ╭──┴──╮ ",
    " │ ◉ ◉ │ ",
    " │ ╶─╴ │ ",
    " ╰─┬─┬─╯ ",
    "╭──┴─┴──╮",
]
ROBOT_WIDTH = max(len(line) for line in ROBOT_ART)


def _robot_rows():
    """
    Generates the list of strings representing the robot art, colored appropriately.

    :return: A list of colored strings for the robot art.
    """
    eye = f"{CYAN}◉{TerminalUI.PRIMARY}"
    return [f"{TerminalUI.PRIMARY}{line.ljust(ROBOT_WIDTH).replace('◉', eye)}{RESET}" for line in ROBOT_ART]


def render_banner(model: str, pipeline: str, session_id: str, cwd: str, width: Optional[int] = None) -> str:
    """
    Renders the initial welcome card displayed when the chat interface opens.

    This card provides metadata about the current session, including model, pipeline,
    session ID, and current working directory.

    :param model: The name of the active model.
    :param pipeline: The name of the active pipeline.
    :param session_id: The unique identifier for the current session.
    :param cwd: The current working directory.
    :param width: Optional maximum width for rendering.
    :return: The formatted ANSI string for the banner.
    """
    home = os.path.expanduser("~")
    if cwd.startswith(home):
        cwd = "~" + cwd[len(home):]
    inner = min((width or terminal_width()) - 2, 76) - 2
    title = (" " + _t("help.jarvis_agent_title", PRIMARY=TerminalUI.PRIMARY, RESET=RESET, BOLD=BOLD, GREY=GREY) + " ")
    rows = [
        "",
        f"  {GREY}model    {RESET} {model}",
        f"  {GREY}pipeline {RESET} {pipeline}",
        f"  {GREY}session  {RESET} {session_id[:8]}",
        f"  {GREY}cwd      {RESET} {_truncate(cwd, inner - 13 - (ROBOT_WIDTH + 4 if inner >= 52 else 0))}",
        "",
    ]
    # A small robot on the right, when there is room for it.
    if inner >= 52:
        rows = [row + " " * max(0, inner - visible_len(row) - ROBOT_WIDTH - 3) + art + "   "
                for row, art in zip(rows, _robot_rows())]
    hint = ("  " + _t("help.banner_hint", GREY=GREY, RESET=RESET))
    return "\n".join([render_card(title, rows, inner), hint])


CARD_BORDER = "\033[38;5;240m"


def render_card(title: str, rows, inner: int) -> str:
    """
    Renders a bordered card structure.

    This is used for the banner and permission panels, providing a consistent visual container.

    :param title: The title text displayed in the top border.
    :param rows: A list of strings representing the body content lines.
    :param inner: The internal width of the card content area.
    :return: The formatted ANSI string for the card.
    """
    border = CARD_BORDER
    top = f"{border}╭─{RESET}{title}{border}{'─' * max(0, inner - 1 - visible_len(title))}╮{RESET}"
    body = [f"{border}│{RESET}{row}{' ' * max(0, inner - visible_len(row))}{border}│{RESET}" for row in rows]
    bottom = f"{border}╰{'─' * inner}╯{RESET}"
    return "\n".join([top, *body, bottom])


# ---------------------------------------------------------------- live area

def render_live_line(state: LiveState, frame: int) -> str:
    """
    Renders the dynamic spinner line shown while the agent is actively working.

    This line updates in place to show progress, time elapsed, and current task/tool.

    :param state: The current LiveState object.
    :param frame: The current frame index for the spinner animation.
    :return: The formatted ANSI string for the live status line.
    """
    if not state.busy:
        return ""
    spinner = SPINNER_FRAMES[frame % len(SPINNER_FRAMES)]
    if state.cancelling:
        label = _t("status.interrupting")
    else:
        agent = state.agent or "agent"
        label = f"{agent} {state.phase or 'working'}..."
    details = [format_duration(state.elapsed())]
    if state.max_iterations:
        details.append(_t("status.iteration_progress", iteration=state.iteration, max_iterations=state.max_iterations))
    if state.tokens:
        details.append(f"{format_tokens(state.tokens)} tok")
    details.append(_t("status.interrupt_prompt"))
    sub = []
    if state.task and not state.cancelling:
        sub.append(f"  {GREY}{ELBOW}  {_truncate(state.task, 90)}{RESET}")
    if state.tool and not state.cancelling:
        sub.append(f"  {GREY}   {GREEN}{BULLET}{RESET} {GREY}{_truncate(state.tool, 86)}{RESET}")
    task = "".join("\n" + line for line in sub)
    queued = ("\n  " + _t("status.queued_items", GREY=GREY, state=_truncate(state.queued[0], 80), state1=' (+' + str(len(state.queued) - 1) + ')' if len(state.queued) > 1 else '', RESET=RESET)) if state.queued else ""
    return f"\n{TerminalUI.PRIMARY}{spinner} {label}{RESET} {GREY}({' · '.join(details)}){RESET}{task}{queued}"


def render_status_bar(model: str, session_id: str, pipeline: str, state: LiveState, hint: str = "") -> str:
    """
    Renders the persistent status bar at the bottom of the UI.

    Displays key session metadata and context pressure if available.

    :param model: The selected model name.
    :param session_id: The session identifier.
    :param pipeline: The active pipeline name.
    :param state: The current LiveState object.
    :param hint: An optional hint string for the status bar.
    :return: The formatted ANSI string for the status bar.
    """
    parts = [model or _t("status.no_model_selected"), f"session {session_id[:8]}", pipeline]
    if state.context_pressure is not None:
        parts.append(f"ctx {min(state.context_pressure, 9.99):.0%}")
    left = " · ".join(parts)
    right = hint or _t("help.status_bar_hint")
    return f"{GREY} {left}   {DIM}{right}{RESET}"


def render_transcript(entries, session_id: str, request: str = "") -> str:
    """
    Renders the history of messages for a resumed session.

    It iterates through the provided entries, rendering user and agent messages appropriately.

    :param entries: A list of message history dictionaries.
    :param session_id: The session identifier.
    :param request: An optional string describing the context of the session resume.
    :return: The combined ANSI string representing the conversation history.
    """
    lines = [("\n" + _t("status.resumed_session_header", GREY=GREY, session_id=session_id[:8], request=(' · ' + _truncate(request, 60)) if request else '', RESET=RESET))]
    if not entries:
        lines.append(_t("status.no_messages_in_history", GREY=GREY, RESET=RESET))
    for entry in entries:
        if entry.get("role") == "user":
            lines.append(render_user_message(entry.get("text", "")))
        else:
            lines.append(render_message(str(entry.get("text", ""))))
    lines.append(("\n" + _t("status.end_of_history", GREY=GREY, RESET=RESET)))
    return "\n".join(lines)


def render_permission(tool: str, params: Dict[str, Any], keys: bool = True) -> str:
    """
    Renders the full approval box for a gated tool call.

    This includes the tool name, the summary of its arguments, a preview of the action,
    and the interactive choice buttons (Allow, Deny, Always).

    :param tool: The name of the tool being called.
    :param params: The parameters for the tool.
    :param keys: Whether to display keyboard shortcuts in the choices.
    :return: The formatted ANSI string for the permission panel.
    """
    from ai.agents.tool_preview import always_scope, request_summary

    subject, body = request_summary(tool, params)
    head = f"\n{TerminalUI.WARN}?{RESET} {BOLD}{tool}{RESET}" + (f"  {subject}" if subject else "")
    scope = always_scope(tool, params)
    always = ("   " + _t("permission.always_allowed_label", GREEN=GREEN, RESET=RESET, GREY=GREY, scope=_display_path(scope))) if scope else ""
    choices = ("  " + _t("permission.allow_deny_choices", GREEN=GREEN, RESET=RESET, always=always, RED=RED, keys=f" {GREY}(esc){RESET}" if keys else ""))
    return "\n".join([head, *body, choices])


def permission_choices(tool: str, params: Dict[str, Any]):
    """
    Generates the list of available choices for a gated tool call.

    The choices include 'Allow', 'Deny', and optionally 'Always' if the tool has a defined scope.

    :param tool: The name of the tool.
    :param params: The parameters for the tool.
    :return: A list of tuples: (key, label, choice_enum).
    """
    from ai.agents.agent_io import PERMISSION_ALWAYS, PERMISSION_NO, PERMISSION_YES
    from ai.agents.tool_preview import always_scope

    scope = always_scope(tool, params)
    choices = [("y", _t("permission.choice_allow"), PERMISSION_YES)]
    if scope:
        choices.append(("a", _t("permission.choice_always", scope=_truncate(_display_path(scope), 40)), PERMISSION_ALWAYS))
    choices.append(("n", _t("permission.choice_deny"), PERMISSION_NO))
    return choices


def render_permission_panel(tool: str, params: Dict[str, Any], width: Optional[int] = None,
                            selected: int = 0) -> str:
    """
    Renders the full-screen approval panel for a gated tool call.

    This panel presents the tool details, a preview of the intended action, and the interactive
    selection buttons, highlighting the currently selected option.

    :param tool: The name of the tool.
    :param params: The parameters for the tool.
    :param width: Optional maximum width for rendering.
    :param selected: The index of the currently highlighted choice.
    :return: The formatted ANSI string for the permission panel.
    """
    from ai.agents.tool_preview import request_summary

    warn = TerminalUI.WARN
    inner = max(30, (width or terminal_width()) - 2)
    subject, body = request_summary(tool, params)
    title = (" " + _t("permission.required_title", warn=warn, BOLD=BOLD, RESET=RESET) + " ")
    rows = ["", f"  {BOLD}{tool}{RESET}" + (f"  {subject}" if subject else "")]
    if body:
        rows.append("")
        rows += [_fit(line, inner - 1) for line in body]
    rows.append("")
    buttons = []
    for i, (key, label, _) in enumerate(permission_choices(tool, params)):
        color = RED if key == "n" else GREEN
        if i == selected:
            buttons.append(f"\033[7m{color} {key} {RESET}\033[7m {label} {RESET}")
        else:
            buttons.append(f"{color}[{key}]{RESET} {label}")
    rows.append(_fit("  " + "   ".join(buttons), inner - 1))
    rows.append(("  " + _t("permission.selection_hint", GREY=GREY, RESET=RESET)))
    top = f"{warn}╭─{RESET}{title}{warn}{'─' * max(0, inner - 1 - visible_len(title))}╮{RESET}"
    middle = [f"{warn}│{RESET}{row}{' ' * max(0, inner - visible_len(row))}{warn}│{RESET}" for row in rows]
    bottom = f"{warn}╰{'─' * inner}╯{RESET}"
    return "\n".join([top, *middle, bottom])


def _fit(text: str, width: int) -> str:
    """
    Truncates a string to fit within a specified visible width while preserving ANSI color codes.

    :param text: The input string.
    :param width: The maximum visible width allowed.
    :return: The truncated string, potentially ending with '...'.
    """
    if visible_len(text) <= width:
        return text
    out, seen, i = "", 0, 0
    while i < len(text) and seen < width - 1:
        match = _ANSI_RE.match(text, i)
        if match:
            out += match.group(0)
            i = match.end()
            continue
        out += text[i]
        seen += 1
        i += 1
    return out + f"...{RESET}"


def render_permission_answer(tool: str, params: Dict[str, Any], choice: str) -> Optional[str]:
    """
    Renders the transcript entry that appears after a permission choice is made.

    Only renders a line if the choice was 'Always', indicating a permanent rule change.

    :param tool: The name of the tool.
    :param params: The parameters for the tool.
    :param choice: The key corresponding to the choice made (e.g., 'y', 'a', 'n').
    :return: The formatted ANSI string for the transcript, or None.
    """
    from ai.agents.agent_io import PERMISSION_ALWAYS
    from ai.agents.tool_preview import always_scope

    scope = always_scope(tool, params) if choice == PERMISSION_ALWAYS else None
    return ("  " + _t("permission.always_allowed_transcript", GREY=GREY, scope=_display_path(scope), RESET=RESET)) if scope else None