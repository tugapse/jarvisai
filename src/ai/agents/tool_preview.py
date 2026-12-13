"""Human-readable previews of tool calls that need approval (HIL).

Shared by the chat UI permission box, the classic console prompt and the web
UI (which strips the colors). Returns ANSI-colored lines.
"""

import difflib
import os
import shutil
from typing import Any, Dict, List, Optional, Tuple
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string translation based on a key.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"agents.tool_preview.{key}", **kwargs)


RESET = "\033[0m"
BOLD = "\033[1m"
GREY = "\033[38;5;245m"
RED = "\033[38;5;167m"
GREEN = "\033[38;5;108m"

MAX_PREVIEW_LINES = 8
MAX_DIFF_LINES = 12
MAX_LINE_LEN = 110


def _clip(line: str, limit: int = MAX_LINE_LEN) -> str:
    """
    Truncates a line to a specified limit, ensuring it ends with '...' if clipped.

    Args:
        line: The string line to clip.
        limit: The maximum allowed length for the line.

    Returns:
        The clipped or original line.
    """
    line = line.rstrip("\n").replace("\t", "    ")
    return line if len(line) <= limit else line[: limit - 1] + "..."


def _more(count: int) -> str:
    """
    Generates a status message indicating that more lines follow.

    Args:
        count: The number of remaining lines.

    Returns:
        An ANSI-colored string indicating more content.
    """
    return ("    " + _t("status.more_lines", GREY=GREY, count=count, count1='s' if count != 1 else '', RESET=RESET))


def _block(text: str, prefix: str, color: str, limit: int = MAX_PREVIEW_LINES) -> List[str]:
    """
    Formats a block of text into a list of preview lines, applying clipping and truncation.

    Args:
        text: The content text to display.
        prefix: The prefix string to prepend to each line (e.g., '+').
        color: The ANSI color code for the prefix.
        limit: The maximum number of lines to display before showing a 'more' indicator.

    Returns:
        A list of formatted strings representing the preview block.
    """
    lines = str(text or "").splitlines() or [""]
    out = [f"    {color}{prefix} {_clip(line)}{RESET}" for line in lines[:limit]]
    if len(lines) > limit:
        out.append(_more(len(lines) - limit))
    return out


def _target(params: Dict[str, Any]) -> str:
    """
    Determines the target path or location from the provided parameters.

    Args:
        params: A dictionary containing tool parameters.

    Returns:
        The determined path string, defaulting to "@ROOT".
    """
    return str(params.get("path") or params.get("filepath") or params.get("location") or "@ROOT")


def _shown_path(path: str) -> str:
    """
    Converts an internal path representation to a user-friendly relative path.

    Paths are relative to the AI root: '@ROOT/' adds nothing on screen.

    Args:
        path: The path string from the tool parameters.

    Returns:
        The path string suitable for display.
    """
    return path.replace("@ROOT/", "") if path != "@ROOT" else "."


def _width() -> int:
    """
    Determines the effective terminal width for layout purposes.

    Returns:
        An integer representing the calculated terminal width, clamped between 40 and 160.
    """
    try:
        return max(40, min(shutil.get_terminal_size((100, 24)).columns, 160))
    except Exception:
        return 100


def diff_lines(search: str, replace: str, limit: int = MAX_DIFF_LINES) -> List[str]:
    """
    Generates a line-by-line difference view between two strings (search and replace).

    Only the lines a patch changes, with one line of context around each change, are shown.

    Args:
        search: The original content string.
        replace: The new content string.
        limit: The maximum number of diff lines to display.

    Returns:
        A list of strings representing the diff output, including context markers.
    """
    old = str(search or "").splitlines()
    new = str(replace or "").splitlines()
    out: List[str] = []
    for group in difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(1):
        if out:
            out.append(f"    {GREY}  ⋮{RESET}")
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                out += [f"    {GREY}  {_clip(line)}{RESET}" for line in old[i1:i2]]
                continue
            out += [f"    {RED}- {_clip(line)}{RESET}" for line in old[i1:i2]]
            out += [f"    {GREEN}+ {_clip(line)}{RESET}" for line in new[j1:j2]]
    if not out:
        return [("    " + _t("status.no_change", GREY=GREY, RESET=RESET))]
    if len(out) > limit:
        out = out[:limit] + [_more(len(out) - limit)]
    return out


def _split_chain(command: str) -> List[str]:
    """
    Splits a complex shell command string (e.g., 'a && b || c') into logical parts,
    preserving the top-level operators ('&&', '||').

    Args:
        command: The full command string.

    Returns:
        A list of command segments, each potentially containing an operator.
    """
    parts, current, quote, i = [], "", "", 0
    while i < len(command):
        ch = command[i]
        if quote:
            if ch == quote:
                quote = ""
            elif ch == "\\" and quote == '"' and i + 1 < len(command):
                current += ch + command[i + 1]
                i += 2
                continue
        elif ch in "'\"":
            quote = ch
        elif command.startswith(" && ", i) or command.startswith(" || ", i):
            parts.append(current.strip())
            current = command[i + 1:i + 3]
            i += 3
            continue
        current += ch
        i += 1
    parts.append(current.strip())
    return [p for p in parts if p]


def command_lines(command: str, width: Optional[int] = None) -> List[str]:
    """
    Formats a shell command string for readable display, wrapping long steps.

    Each '&&' step is laid out on a new line, and long steps are wrapped with an indent.

    Args:
        command: The shell command string.
        width: Optional desired width for wrapping; defaults to terminal width minus padding.

    Returns:
        A list of strings, each representing a line of the formatted command.
    """
    import textwrap

    width = (width or _width()) - 6
    command = " ".join(str(command or "").split())
    if len(command) <= width:
        return [f"    {command}"]
    lines = []
    for part in _split_chain(command):
        wrapped = textwrap.wrap(part, width, subsequent_indent="    ", break_long_words=True,
                                break_on_hyphens=False) or [part]
        lines += [f"    {line}" for line in wrapped]
    return lines


def request_summary(tool: str, params: Dict[str, Any]) -> Tuple[str, List[str]]:
    """
    Generates a summary (subject) and a detailed body preview for a specific tool call.

    Args:
        tool: The name of the tool being called.
        params: The parameters dictionary for the tool.

    Returns:
        A tuple containing (subject string, list of body lines).
    """
    params = params if isinstance(params, dict) else {}

    if tool == "execute_command":
        target = _target(params)
        subject = f"in {_shown_path(target)}" if target != "@ROOT" else ""
        return subject, command_lines(params.get("command", ""))

    if tool == "write_file":
        path = _target(params)
        content = str(params.get("content") or "")
        exists = os.path.exists(path.replace("@ROOT/", "").replace("@ROOT", ".") or ".")
        n = len(content.splitlines())
        subject = _t("status.file_summary", path=_shown_path(path), GREY=GREY, exists='overwrite' if exists else 'new file', n=n, n1='s' if n != 1 else '', RESET=RESET)
        return subject, _block(content, "+", GREEN)

    if tool == "patch_file":
        return _shown_path(_target(params)), diff_lines(params.get("search", ""), params.get("replace", ""))

    if tool == "delete_file":
        return f"{RED}{_shown_path(_target(params))}{RESET}", []

    # Generic tool (e.g. MCP): show the arguments
    items = list(params.items())
    lines = [f"    {GREY}{str(key):<10}{RESET}{_clip(str(value), MAX_LINE_LEN - 14)}" for key, value in items[:6]]
    if len(items) > 6:
        lines.append(("    " + _t("status.more_items", GREY=GREY, items=len(items) - 6, RESET=RESET)))
    return "", lines


def always_scope(tool: str, params: Dict[str, Any]) -> Optional[str]:
    """
    Determines the scope of an "always" answer for a given tool call.

    Args:
        tool: The name of the tool.
        params: The parameters dictionary for the tool.

    Returns:
        A string describing the scope if an "always" rule exists, otherwise None.
    """
    from ai.agents.approval_scope import describe, rule_for
    from ai.tools.mcp.admin import ALWAYS_GATED

    rule = rule_for(tool, params if isinstance(params, dict) else {}, ALWAYS_GATED)
    return describe(rule) if rule else None


def describe_tool_request(tool: str, params: Dict[str, Any]) -> List[str]:
    """
    Assembles the complete description for a gated tool request, including the subject,
    the body preview, and the scope of an "always" response.

    Args:
        tool: The name of the tool being called.
        params: The parameters dictionary for the tool.

    Returns:
        A list of strings detailing the tool request.
    """
    subject, body = request_summary(tool, params)
    lines = [f"  {BOLD}{tool}{RESET}" + (f"  {subject}" if subject else ""), *body]
    scope = always_scope(tool, params)
    lines.append(("  " + _t("status.always_scope", GREY=GREY, scope=scope or 'this call only', RESET=RESET)))
    return lines