"""ai ps: the JARVIS instances running on this machine (also ai sessions running).

This module provides the command-line interface for listing all currently active JARVIS instances
and sessions running on the system. It displays detailed information such as PID, mode,
uptime, model, and current activity in a readable table format, or as JSON if requested.
"""
import os
from datetime import datetime
from typing import Dict, List, Optional

from ai.cli.base import add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Retrieves a translated string from the LocaleService using a given key.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to pass to the translation function.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.ps.{key}", **kwargs)


NAME = "ps"
HELP = _t("help.list")
DESCRIPTION = (_t("help.description") + "\n")

DEFAULTS = {"list_running": False, "ps_json": False}

LEGACY = {}

# Table columns, in order. ACTIVITY takes what is left of the line.
COLUMNS = ("PID", "MODE", "FOLDER", "UP", "MODEL", "ACTIVITY")


def add_json_option(parser) -> None:
    """Adds the --json option to the command parser, enabling JSON output."""
    parser.add_argument("--json", dest="ps_json", action="store_true", help=_t("help.json_option"))


def register(subparsers, parent):
    """Registers the 'ps' command with the command parser structure.

    Args:
        subparsers: The subparsers object to register the command against.
        parent: The parent object (likely the main CLI parser).
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s [--json]")
    add_json_option(parser)
    parser.set_defaults(list_running=True)


def add_legacy(parser):
    """Placeholder for adding legacy command support."""
    pass


# --- rendering ----------------------------------------------------------------------

def _home(path: str) -> str:
    """Converts a full path to a path relative to the user's home directory, using '~' for the home directory."""
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    return "~" + path[len(home):] if home and path.startswith(home + os.sep) else path


def format_uptime(started: str, now: Optional[datetime] = None) -> str:
    """
    Calculates the duration since a given start time and formats it into a human-readable string.

    Args:
        started: The start time string in "%Y-%m-%d %H:%M:%S" format.
        now: The current datetime object to use for calculation; defaults to datetime.now().

    Returns:
        A formatted string representing the duration (e.g., '5m', '2d4h'), or '?' if parsing fails.
    """
    try:
        seconds = int(((now or datetime.now()) - datetime.strptime(started, "%Y-%m-%d %H:%M:%S")).total_seconds())
    except (TypeError, ValueError):
        return "?"
    seconds = max(0, seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, hours, days = seconds // 60, seconds // 3600, seconds // 86400
    if hours < 1:
        return f"{minutes}m"
    if days < 1:
        return f"{hours}h{minutes % 60:02d}m"
    return f"{days}d{hours % 24}h"


def _truncate(text: str, width: int) -> str:
    """Truncates a string to a specified width, appending '...' if truncation occurs."""
    if width <= 0:
        return ""
    return text if len(text) <= width else text[:max(0, width - 1)] + "..."


def _truncate_left(text: str, width: int) -> str:
    """
    Truncates a string from the left, ensuring the end of the string is preserved.
    This is typically used for file paths.

    Args:
        text: The string to truncate.
        width: The maximum allowed width.

    Returns:
        The truncated string, preserving the end characters.
    """
    return text if len(text) <= width else "..." + text[-(width - 1):]


def activity_text(inst: Dict[str, str]) -> str:
    """
    Generates the text for the ACTIVITY cell based on the instance's state.

    Args:
        inst: A dictionary representing a running instance.

    Returns:
        A string describing the current activity, or "-" if no activity is present.
    """
    activity = inst.get("activity") or ""
    waiting = inst.get("waiting")
    if waiting and inst.get("mode") != "server":
        prefix = _t("status.waiting_prefix", waiting=waiting)
        return f"{prefix} · {activity}" if activity and activity not in ("ready", "starting") else prefix
    return activity or "-"


def rows(instances: List[Dict[str, str]], now: Optional[datetime] = None) -> List[List[str]]:
    """
    Converts a list of instance dictionaries into a list of rows, where each row is a list of cell strings.

    Args:
        instances: A list of dictionaries, each representing a running instance.
        now: An optional datetime object to use for uptime calculation.

    Returns:
        A list of lists, where each inner list represents a row of data.
    """
    result = []
    for inst in instances:
        folder = _home(inst.get("cwd", "")) or "-"
        if inst.get("mode") == "server" and inst.get("endpoint"):
            folder = inst["endpoint"]
        result.append([
            inst.get("pid", "?"),
            inst.get("mode", "?"),
            folder,
            format_uptime(inst.get("started", ""), now),
            inst.get("model") or "-",
            activity_text(inst),
        ])
    return result


def render_table(instances: List[Dict[str, str]], width: int = 120, color: bool = True,
                 now: Optional[datetime] = None) -> str:
    """
    Renders the list of instances into a formatted, aligned table string.

    Args:
        instances: The list of instance dictionaries to display.
        width: The total width of the terminal/output area.
        color: Whether to apply ANSI color codes to the output.
        now: An optional datetime object for uptime calculation.

    Returns:
        A string containing the fully formatted table.
    """
    from ai.color import Color
    cyan, dim, reset = (Color.CYAN, Color.DIM, Color.RESET) if color else ("", "", "")

    table = rows(instances, now)
    widths = [max(len(COLUMNS[i]), *(len(r[i]) for r in table)) for i in range(len(COLUMNS))]
    widths[2] = min(widths[2], 40)   # folder
    widths[4] = min(widths[4], 24)   # model
    fixed = sum(widths[:-1]) + 2 * (len(COLUMNS) - 1)
    widths[-1] = max(10, min(widths[-1], width - fixed))

    def line(cells):
        """Helper function to format a single row of cells with padding and truncation."""
        out = []
        for i, cell in enumerate(cells):
            cell = _truncate_left(cell, widths[i]) if i == 2 else _truncate(cell, widths[i])
            out.append(cell if i == len(cells) - 1 else cell.ljust(widths[i]))
        return "  ".join(out).rstrip()

    lines = [f"{cyan}{line(COLUMNS)}{reset}"]
    indent = " " * (widths[0] + 2)
    for inst, cells in zip(instances, table):
        lines.append(line(cells))
        detail = inst.get("command", "")
        if inst.get("session"):
            detail += ("  " + _t("status.session_detail", inst=inst['session'][:8]))
        if detail:
            lines.append(f"{dim}{indent}{_truncate(detail, max(10, width - len(indent)))}{reset}")
    return "\n".join(lines)


def running_instances(exclude_pid: Optional[int] = None) -> List[Dict[str, str]]:
    """
    Retrieves a list of all currently running JARVIS instances.

    It queries the ProcessManager and attempts to resolve the CWD for instances
    that do not explicitly record it by reading the /proc filesystem on Linux.

    Args:
        exclude_pid: An optional PID to exclude from the results (e.g., the current process).

    Returns:
        A list of dictionaries, each describing a running instance.
    """
    from ai.services.directory_manager import DirectoryManager
    from ai.services.process_manager import ProcessManager
    instances = ProcessManager.list_instances(DirectoryManager().get_pid_directory())
    instances = [i for i in instances if exclude_pid is None or i.get("pid") != str(exclude_pid)]
    for inst in instances:
        if not inst.get("cwd"):   # an older JARVIS that doesn't record it: ask the OS (Linux)
            try:
                inst["cwd"] = os.readlink(f"/proc/{int(inst['pid'])}/cwd")
            except (OSError, ValueError, KeyError):
                pass
    return instances


# --- handlers -----------------------------------------------------------------------

def list_running(prog, args, directory_manager) -> None:
    """
    Handles the execution of the 'ai ps' command.

    If --json is set, it prints the instances as a JSON array to stdout.
    Otherwise, it prints a formatted table to stdout, or an error message if no instances are found.

    Args:
        prog: The program object.
        args: The parsed command-line arguments.
        directory_manager: The directory manager service instance.
    """
    import json
    import shutil
    import sys
    if not getattr(args, "list_running", False):
        return
    instances = running_instances(exclude_pid=os.getpid())
    if getattr(args, "ps_json", False):
        sys.stdout.write(json.dumps(instances, indent=2) + "\n")
        sys.exit(0)
    if not instances:
        sys.stdout.write((_t("error.no_instances_running") + "\n"))
        sys.exit(0)
    width = shutil.get_terminal_size((120, 24)).columns
    sys.stdout.write(render_table(instances, width=width, color=sys.stdout.isatty()) + "\n")
    sys.exit(0)


MAINTENANCE = (list_running,)