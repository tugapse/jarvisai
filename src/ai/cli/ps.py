"""``ai ps``: the JARVIS instances running on this machine (also ``ai sessions running``)."""
import os
from datetime import datetime
from typing import Dict, List, Optional

from ai.cli.base import add_command

NAME = "ps"
HELP = "List the JARVIS instances running on this machine"
DESCRIPTION = """Every running JARVIS (chat, agent, knowledge build, server) registers itself with its
folder, model and what it is doing right now. This lists them.

  ai ps                            table of the running instances
  ai ps --json                     the same as JSON, every field
  ai sessions running              same as ai ps
"""

DEFAULTS = {"list_running": False, "ps_json": False}

LEGACY = {}

# Table columns, in order. ACTIVITY takes what is left of the line.
COLUMNS = ("PID", "MODE", "FOLDER", "UP", "MODEL", "ACTIVITY")


def add_json_option(parser) -> None:
    parser.add_argument("--json", dest="ps_json", action="store_true", help="Print JSON with every field")


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s [--json]")
    add_json_option(parser)
    parser.set_defaults(list_running=True)


def add_legacy(parser):
    pass


# --- rendering ----------------------------------------------------------------------

def _home(path: str) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "~"
    return "~" + path[len(home):] if home and path.startswith(home + os.sep) else path


def format_uptime(started: str, now: Optional[datetime] = None) -> str:
    """'2026-12-05 22:11:42' -> '5m', '3h12m', '2d4h'; '?' when it can't be read."""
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
    if width <= 0:
        return ""
    return text if len(text) <= width else text[:max(0, width - 1)] + "…"


def _truncate_left(text: str, width: int) -> str:
    """Keeps the end of a path, which tells folders apart."""
    return text if len(text) <= width else "…" + text[-(width - 1):]


def activity_text(inst: Dict[str, str]) -> str:
    """The ACTIVITY cell: a client whose request has no first token yet shows that it waits."""
    activity = inst.get("activity") or ""
    waiting = inst.get("waiting")
    if waiting and inst.get("mode") != "server":
        prefix = f"waiting for {waiting}"
        return f"{prefix} · {activity}" if activity and activity not in ("ready", "starting") else prefix
    return activity or "-"


def rows(instances: List[Dict[str, str]], now: Optional[datetime] = None) -> List[List[str]]:
    """One row of plain cells per instance, in COLUMNS order."""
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
    """The instances as an aligned table fitting ``width`` columns; the detail line under each
    row shows the command and, for an agent, its session id."""
    from ai.color import Color
    cyan, dim, reset = (Color.CYAN, Color.DIM, Color.RESET) if color else ("", "", "")

    table = rows(instances, now)
    widths = [max(len(COLUMNS[i]), *(len(r[i]) for r in table)) for i in range(len(COLUMNS))]
    widths[2] = min(widths[2], 40)   # folder
    widths[4] = min(widths[4], 24)   # model
    fixed = sum(widths[:-1]) + 2 * (len(COLUMNS) - 1)
    widths[-1] = max(10, min(widths[-1], width - fixed))

    def line(cells):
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
            detail += f"  · session {inst['session'][:8]}"
        if detail:
            lines.append(f"{dim}{indent}{_truncate(detail, max(10, width - len(indent)))}{reset}")
    return "\n".join(lines)


def running_instances(exclude_pid: Optional[int] = None) -> List[Dict[str, str]]:
    """The live instances of the registry, without ``exclude_pid`` (this ``ai ps`` itself)."""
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
    """``ai ps`` / ``ai sessions running``: prints the running instances and exits."""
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
        sys.stdout.write("No JARVIS instances running.\n")
        sys.exit(0)
    width = shutil.get_terminal_size((120, 24)).columns
    sys.stdout.write(render_table(instances, width=width, color=sys.stdout.isatty()) + "\n")
    sys.exit(0)


MAINTENANCE = (list_running,)
