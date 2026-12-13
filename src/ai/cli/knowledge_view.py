"""How `ai knowledge build` looks in the terminal: the agent TUI's card, bullets and closing rule.
Pure functions returning ANSI strings, so they can be tested without a terminal.
"""

import atexit
import os
import sys
import threading
from typing import Any, Dict, List, Optional

from ai.agents.chat_ui import renderer as R
from ai.agents.terminal_ui import TerminalUI
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string from the LocaleService.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.knowledge_view.{key}", **kwargs)


class Busy:
    """
    An animated one-line status ("✻ Preparing the knowledge build...") while there is nothing else
    to show. Only on a terminal; stop() clears the line so the next output starts clean.
    """

    def __init__(self, stream=None, interval: float = 0.1):
        """
        Initializes the Busy indicator.

        Args:
            stream: The stream to write output to (defaults to sys.stdout).
            interval: The delay between animation frames in seconds.
        """
        self.stream = stream
        self.interval = interval
        self.text = ""
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        """
        Checks if the busy indicator thread is currently running.

        Returns:
            True if the thread is active, False otherwise.
        """
        return self._thread is not None

    def _out(self):
        """
        Returns the output stream used by this instance.

        Returns:
            The stream object (sys.stdout or provided stream).
        """
        return self.stream or sys.stdout

    def start(self, text: str) -> None:
        """
        Starts the animated busy indicator.

        Args:
            text: The base text to display in the animation.
        """
        self.text = text
        if self.active or not self._out().isatty():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._spin, name="knowledge-busy", daemon=True)
        self._thread.start()
        atexit.register(self.stop)

    def update(self, text: str) -> None:
        """
        Updates the text displayed by the busy indicator.

        Args:
            text: The new text to display.
        """
        self.text = text

    def _spin(self) -> None:
        """
        The main loop for the animation thread. Writes animated frames to the output stream.
        """
        frame = 0
        while not self._stop.is_set():
            with self._lock:
                if self._stop.is_set():
                    break
                spinner = R.SPINNER_FRAMES[frame % len(R.SPINNER_FRAMES)]
                out = self._out()
                out.write(f"\r\033[2K  {TerminalUI.PRIMARY}{spinner}{R.RESET} {R.GREY}{self.text}...{R.RESET}")
                out.flush()
            frame += 1
            self._stop.wait(self.interval)

    def stop(self) -> None:
        """
        Stops the busy indicator animation and clears the line in the terminal.
        """
        if not self.active:
            return
        with self._lock:
            self._stop.set()
            out = self._out()
            out.write("\r\033[2K")
            out.flush()
        self._thread.join(timeout=1)
        self._thread = None


busy = Busy()

MAX_LISTED = 15  # files shown in the summary; the rest is counted
STATUS_LABEL = {"missing": "new", "outdated": "changed", "error": _t("status.failed_before"), "ok": _t("status.up_to_date")}


def _home(path: str) -> str:
    """
    Converts a path string to use the tilde (~) notation if it is within the user's home directory.

    Args:
        path: The path string to process.

    Returns:
        The path string, potentially starting with '~'.
    """
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path and path.startswith(home) else path


def _tail(text: str, limit: int) -> str:
    """
    Truncates a string, ensuring that if the string is longer than the limit,
    it is shortened while preserving the end portion for identification.

    Args:
        text: The string to potentially truncate.
        limit: The maximum allowed length.

    Returns:
        The truncated or original string.
    """
    return text if len(text) <= limit else "..." + text[-(limit - 1):]


def _plural(n: int, word: str) -> str:
    """
    Returns the pluralized form of a word based on the count.

    Args:
        n: The number.
        word: The singular form of the word.

    Returns:
        The correctly pluralized string.
    """
    return f"{n} {word}{'' if n == 1 else 's'}"


def _reason(item: Dict[str, Any]) -> str:
    """
    Determines the reason(s) why a file is included in the build process based on its status kinds.

    Args:
        item: A dictionary representing a file, containing 'kinds' and 'status'.

    Returns:
        A comma-separated string listing the reasons (e.g., "new, changed").
    """
    labels = []
    for kind in item["kinds"]:
        status = item["status"].get(kind, "")
        label = "forced" if status == "ok" else STATUS_LABEL.get(status, "")
        if label and label not in labels:
            labels.append(label)
    return ", ".join(labels)


def render_summary(preview: Dict[str, Any], project: str, mode: str, width: Optional[int] = None) -> str:
    """
    Renders the main summary card for the knowledge build process.

    This card displays project details, source/output paths, file counts, and a list of files being processed.

    Args:
        preview: A dictionary containing build preview data (files, source_root, output, etc.).
        project: The name of the project.
        mode: The current build mode (e.g., 'build', 'check').
        width: Optional maximum width for rendering.

    Returns:
        A string containing the fully formatted ANSI-colored summary.
    """
    inner = min((width or R.terminal_width()) - 2, 76) - 2
    title = (" " + _t("status.knowledge_build_title", PRIMARY=TerminalUI.PRIMARY, RESET=R.RESET, BOLD=R.BOLD, GREY=R.GREY) + " ")
    source = os.path.relpath(preview["source_root"], project) if preview.get("source_root") else "."
    source = f"{source} ({preview.get('extensions') or 'all'})"
    rows = [
        "",
        f"  {R.GREY}project {R.RESET} {_tail(_home(project), inner - 12)}",
        f"  {R.GREY}source  {R.RESET} {R._truncate(source, inner - 12)}",
        f"  {R.GREY}output  {R.RESET} {_tail(_home(preview.get('output') or ''), inner - 12)}",
        f"  {R.GREY}mode    {R.RESET} {mode}",
        "",
    ]
    lines = [R.render_card(title, rows, inner), _render_orphans(preview.get("orphans") or [])]

    files: List[Dict[str, Any]] = preview["files"]
    kinds = {}
    for item in files:
        for kind in item["kinds"]:
            kinds[kind] = kinds.get(kind, 0) + 1
    split = " · ".join(f"{kind} {n}" for kind, n in sorted(kinds.items()))
    if files or not preview.get("orphans"):
        lines.append(("\n" + _t("status.knowledge_build_process_start", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD, files=_plural(len(files), 'file'), GREY=R.GREY, preview=_plural(preview['calls'], 'model call'), split=f' ({split})' if split else '')))
    name_width = min(max((len(i["file"]) for i in files[:MAX_LISTED]), default=0), inner - 30)
    for n, item in enumerate(files[:MAX_LISTED]):
        prefix = f"  {R.GREY}{R.ELBOW}{R.RESET}  " if n == 0 else "     "
        name = R._truncate(item["file"], name_width).ljust(name_width)
        lines.append(f"{prefix}{name}  {R.CYAN}{', '.join(item['kinds'])}{R.RESET}  {R.GREY}{_reason(item)}{R.RESET}")
    if len(files) > MAX_LISTED:
        lines.append(("     " + _t("status.file_to_process_count", GREY=R.GREY, MAX_LISTED=len(files) - MAX_LISTED, RESET=R.RESET)))
    if preview.get("remaining"):
        lines.append(("  " + _t("status.more_files_remaining", GREY=R.GREY, preview=_plural(preview['remaining'], 'more file'), RESET=R.RESET)))
    return "\n".join(lines)


def _render_orphans(orphans: List[Dict[str, Any]]) -> str:
    """
    Renders a single line summarizing outputs that are being removed because their source files are gone.

    Args:
        orphans: A list of dictionaries representing orphaned outputs.

    Returns:
        A string containing the orphan summary line, or a message indicating none exist.
    """
    if not orphans:
        return ("\n" + _t("status.no_orphans_to_remove", GREY=R.GREY, BULLET=R.BULLET, RESET=R.RESET))
    sources = len({os.path.splitext(item["file"])[0] for item in orphans})
    return (("\n" + _t("status.orphans_to_remove_count", RED=R.RED, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD, orphans=_plural(len(orphans), 'output'), GREY=R.GREY, sources=_plural(sources, 'source'))))


def render_pruned(removed: List[Dict[str, Any]]) -> str:
    """
    Renders a summary line detailing outputs that were pruned (removed) because their source was deleted or moved.

    Args:
        removed: A list of dictionaries representing pruned outputs.

    Returns:
        A string containing the pruned output summary, or an empty string if none were removed.
    """
    if not removed:
        return ""
    kinds: Dict[str, int] = {}
    for item in removed:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    split = " · ".join(f"{kind} {n}" for kind, n in sorted(kinds.items()))
    return (("  " + _t("status.pruned_output_summary", GREY=R.GREY, removed=_plural(len(removed), 'output'), split=split, RESET=R.RESET)))


def render_nothing_to_do(preview: Dict[str, Any]) -> str:
    """
    Renders the message indicating that the knowledge base is already up to date.

    Args:
        preview: A dictionary containing build preview data.

    Returns:
        A string containing the "up to date" message.
    """
    return (("\n" + _t("status.knowledge_up_to_date_message", GREEN=R.GREEN, RESET=R.RESET, GREY=R.GREY, preview=_home(preview.get('output') or ''))))


def render_question(preview: Dict[str, Any]) -> str:
    """
    Renders the prompt/question box displayed to the user, asking for confirmation on actions.

    Args:
        preview: A dictionary containing build preview data (files and orphans).

    Returns:
        A string containing the prompt, including options for confirmation.
    """
    files = len(preview["files"])
    removed = len(preview.get("orphans") or [])
    if not files:
        head = (("\n" + _t("question.remove_orphans_prompt", WARN=TerminalUI.WARN, RESET=R.RESET, BOLD=R.BOLD, removed=_plural(removed, 'output'), GREY=R.GREY)))
        return _t("question.remove_orphans_options", head=head, GREEN=R.GREEN, RESET=R.RESET, RED=R.RED)
    also = (" " + _t("question.remove_orphans_removal_note", removed=_plural(removed, 'output'))) if removed else ""
    head = (("\n" + _t("question.build_knowledge_prompt", WARN=TerminalUI.WARN, RESET=R.RESET, BOLD=R.BOLD, files=_plural(files, 'file'), also=also, GREY=R.GREY, preview=_plural(preview['calls'], 'model call'))))
    return _t("question.build_knowledge_options", head=head, GREEN=R.GREEN, RESET=R.RESET, RED=R.RED)


def render_progress(event: Dict[str, Any], step=None) -> Optional[str]:
    """
    Renders the progress line for a single file during the build process.

    Args:
        event: A dictionary containing the current build event data (index, total, kind, file, event type).
        step: The progress_eta.Step object for time tracking.

    Returns:
        An optional string representing the formatted progress line, or None if the event is not 'done' or 'failed'.
    """
    from ai.services import progress_eta
    where = f"{R.GREY}[{event['index']}/{event['total']}]{R.RESET}"
    label = f"{event['kind']:<9} {event['file']}"
    if event["event"] == "done":
        times = progress_eta.render(step) if step else f"{event['seconds']}s"
        return f"{R.GREEN}{R.BULLET}{R.RESET} {where} {label} {R.GREY}{times}{R.RESET}"
    if event["event"] == "failed":
        return (f"{R.RED}{R.BULLET}{R.RESET} {where} {label}\n"
                f"  {R.GREY}{R.ELBOW}  {R.RED}{R._truncate(str(event.get('error')), 90)}{R.RESET}")
    return None


def render_activity(event: Dict[str, Any], step=None) -> str:
    """
    Renders the build's progress as a single line suitable for process registries (e.g., 'ai ps').

    Args:
        event: A dictionary containing the current build event data.
        step: The progress_eta.Step object for time tracking.

    Returns:
        A string representing the activity line.
    """
    from ai.services import progress_eta
    text = f"[{event['index']}/{event['total']}] {event['kind']} {event['file']}"
    if event["event"] == "failed":
        text += " (failed)"
    left = progress_eta.render_left(step)
    return f"{text} · {left}" if left else text


def render_live(event: Dict[str, Any]) -> str:
    """
    Renders the line shown while a specific file is actively being generated (live feedback).

    Args:
        event: A dictionary containing the current build event data.

    Returns:
        A string showing the spinner, kind, file, and progress count.
    """
    return (f"{TerminalUI.PRIMARY}{R.SPINNER_FRAMES[0]} {event['kind']} {event['file']}...{R.RESET} "
            f"{R.GREY}({event['index']}/{event['total']}){R.RESET}")


def render_done(report: Dict[str, Any], width: Optional[int] = None) -> str:
    """
    Renders the final closing rule/summary line after a knowledge build completes.

    This includes status indicators (success, failure, cancelled), duration, and output paths.

    Args:
        report: A dictionary containing the final build report (seconds, done, failed, cancelled, etc.).
        width: Optional maximum width for rendering.

    Returns:
        A string containing the final summary and any subsequent details (pruned, export).
    """
    failed = len(report["failed"])
    sep = " · "
    if report.get("cancelled"):
        color, label = R.RED, _t("status.interrupted")
    elif failed:
        color, label = R.RED, _t("status.file_failed_count", failed=_plural(failed, 'file'))
    else:
        color, label, sep = R.GREEN, _t("status.build_completed"), " "   # "✓ Done in 12s"
    stats = [R.format_duration(report["seconds"]), _plural(len(report["done"]), "file")]
    if report.get("remaining"):
        stats.append(f"{report['remaining']} remaining")
    text = f" {color}{label}{R.RESET}{R.GREY}{sep}{' · '.join(stats)} "
    width = min((width or R.terminal_width()) - 1, 100)
    rule = "─" * max(3, width - 3 - R.visible_len(text))
    out = ("\n" + _t("status.output_path_display", GREY=R.GREY, text=text, rule=rule, RESET=R.RESET, report=_home(report.get('output') or '')))
    if report.get("pruned"):
        out += "\n" + render_pruned(report["pruned"])
    export = report.get("export")
    if export:
        out += "\n" + render_export(export)
    return out


def render_export(export: Dict[str, Any]) -> str:
    """
    Renders a summary line detailing the export of knowledge to a project path.

    Args:
        export: A dictionary containing export details (path, copied, error).

    Returns:
        A string describing the export action or failure.
    """
    path = _home(export.get("path") or "")
    if export.get("error"):
        return ("  " + _t("error.export_failed", RED=R.RED, path=path, export=export['error'], RESET=R.RESET))
    return (("  " + _t("status.copied_to_path", GREY=R.GREY, path=path, export=_plural(export.get('copied', 0), 'file'), export1=export.get('removed', 0), RESET=R.RESET)))


# --------------------------------------------------------------------------- ai knowledge list

KIND_ORDER = ("docs", "knowledge", "symbols")


def _coverage_color(ok: int, total: int) -> str:
    """
    Determines the ANSI color based on coverage percentage.

    Args:
        ok: The number of items covered.
        total: The total number of items expected.

    Returns:
        The appropriate ANSI color constant (R.GREEN, R.RED, or TerminalUI.PRIMARY).
    """
    if total and ok >= total:
        return R.GREEN
    return R.RED if not ok else TerminalUI.PRIMARY


def coverage_bar(ok: int, total: int, width: int = 16) -> str:
    """
    Generates a visual coverage bar string.

    The bar is colored green if fully covered, amber (primary) if partially covered, and red if empty.

    Args:
        ok: The number of items covered.
        total: The total number of items.
        width: The width of the bar visualization.

    Returns:
        A string representing the colored coverage bar.
    """
    filled = round(width * ok / total) if total else 0
    filled = min(width, max(filled, 1 if ok else 0))
    return f"{_coverage_color(ok, total)}{'█' * filled}{R.GREY}{'░' * (width - filled)}{R.RESET}"


def _pct(ok: int, total: int) -> int:
    """
    Calculates the percentage coverage.

    Args:
        ok: The number of items covered.
        total: The total number of items.

    Returns:
        The percentage as an integer (0-100).
    """
    return int(100 * ok / total) if total else 0


def _ago(timestamp: Optional[float], now: Optional[float] = None) -> str:
    """
    Converts a Unix timestamp into a human-readable 'time ago' string.

    Args:
        timestamp: The time of the event in seconds since the epoch.
        now: The current time in seconds since the epoch (defaults to time.time()).

    Returns:
        A localized string indicating how long ago the event occurred.
    """
    if not timestamp:
        return ""
    import time
    seconds = max(0.0, (now or time.time()) - timestamp)
    if seconds < 60:
        return _t("status.time_ago_just_now")
    if seconds < 3600:
        return _t("status.time_ago_minutes", seconds=int(seconds // 60))
    if seconds < 86400:
        return _t("status.time_ago_hours", seconds=int(seconds // 3600))
    return _t("status.time_ago_days", seconds=int(seconds // 86400))


def _gaps(kind_status: Dict[str, Any]) -> str:
    """
    Generates a summary string of missing, outdated, or failed statuses for a given kind.

    Args:
        kind_status: A dictionary containing counts for different statuses ('missing', 'outdated', 'error').

    Returns:
        A string listing the gaps found (e.g., "missing 2 · outdated 1").
    """
    parts = [f"{kind_status.get(key, 0)} {label}" for key, label in
             (("missing", "missing"), ("outdated", "outdated"), ("error", "failed")) if kind_status.get(key)]
    return " · ".join(parts)


def render_project(info: Dict[str, Any], width: Optional[int] = None) -> str:
    """
    Renders the detailed view for a single project in the knowledge list.

    This includes the project card, coverage bars for each knowledge kind, and a list of sources loaded by agents.

    Args:
        info: A dictionary containing project metadata, status, export info, and sources.
        width: Optional maximum width for rendering.

    Returns:
        A string containing the fully formatted project summary.
    """
    inner = min((width or R.terminal_width()) - 2, 76) - 2
    title = (" " + _t("status.knowledge_title", PRIMARY=TerminalUI.PRIMARY, RESET=R.RESET, BOLD=R.BOLD, GREY=R.GREY) + " ")
    project = info["project"]
    status = info.get("status")
    rows = ["", f"  {R.GREY}project {R.RESET} {_tail(_home(project), inner - 12)}"]
    if status:
        source = os.path.relpath(status["source_root"], project).replace(os.sep, "/")
        exts = status.get("extensions") or ["all"]
        exts_label = _t("status.all_text_files_label") if exts == ["all"] else ", ".join(exts)
        rows.append(f"  {R.GREY}source  {R.RESET} {R._truncate(f'{source} · {exts_label} · ' + _plural(status['source_files'], 'file'), inner - 12)}")
        rows.append(f"  {R.GREY}output  {R.RESET} {_tail(_home(status['output']), inner - 12)}")
        if info.get("export"):
            rows.append(f"  {R.GREY}export  {R.RESET} {_tail(_home(info['export']), inner - 12)}")
    rows.append("")
    lines = [R.render_card(title, rows, inner)]

    if status:
        total = status["source_files"]
        lines.append(("\n" + _t("status.coverage_header", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD)))
        for n, kind in enumerate(KIND_ORDER):
            st = status.get(kind) or {}
            ok = st.get("ok", 0)
            prefix = f"  {R.GREY}{R.ELBOW}{R.RESET}  " if n == 0 else "     "
            gaps = _gaps(st)
            lines.append(f"{prefix}{kind.ljust(10)} {coverage_bar(ok, total)} {str(_pct(ok, total)).rjust(3)}%"
                         f"  {R.GREY}{ok}/{total}{R.RESET}" + (f"  {R.GREY}{gaps}{R.RESET}" if gaps else ""))
        pending = max((sum((status.get(k) or {}).get(key, 0) for key in ("missing", "outdated", "error"))
                       for k in KIND_ORDER), default=0)
        if pending:
            lines.append(("     " + _t("status.knowledge_build_fills_gaps_note", GREY=R.GREY, RESET=R.RESET)))

    sources = info.get("sources") or []
    if sources:
        lines.append(("\n" + _t("status.sources_loaded_by_agents", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD, sources=_plural(len(sources), 'source'), GREY=R.GREY)))
        id_width = max(len(s["id"]) for s in sources)
        output = (status or {}).get("output") or ""
        for n, src in enumerate(sources):
            prefix = f"  {R.GREY}{R.ELBOW}{R.RESET}  " if n == 0 else "     "
            path = src["path"]
            if output and path.startswith(output + os.sep):
                path = "output/" + os.path.relpath(path, output).replace(os.sep, "/")
            else:
                path = _home(path)
            mark = "" if src.get("exists", True) else f"  {R.RED}missing{R.RESET}"
            lines.append(f"{prefix}{src['id'].ljust(id_width)}  {R.CYAN}{src.get('kind', 'auto').ljust(9)}{R.RESET}"
                         f" {R.GREY}{path}{R.RESET}{mark}")
    elif not status:
        lines.append(("\n" + _t("status.no_knowledge_yet_prompt", GREY=R.GREY, RESET=R.RESET)))
    return "\n".join(lines)


def render_projects(projects: List[Dict[str, Any]], width: Optional[int] = None, now: Optional[float] = None) -> str:
    """
    Renders the compact list view of all projects.

    Each project is shown on a single line, displaying its name, coverage per kind, and last updated time.

    Args:
        projects: A list of dictionaries, each representing a project's metadata.
        width: Optional maximum width for rendering.
        now: The current time timestamp for calculating 'time ago'.

    Returns:
        A string containing the formatted list of all projects.
    """
    width = width or R.terminal_width()
    if not projects:
        return (_t("status.no_project_knowledge_yet_prompt", GREY=R.GREY, RESET=R.RESET))
    names = [os.path.basename(p["project"].rstrip(os.sep)) or p["project"] for p in projects]
    paths = [_home(p["project"]) for p in projects]
    name_w = min(max(len(n) for n in names + ["PROJECT"]), 24)
    path_w = min(max(len(p) for p in paths + ["PATH"]), 36)
    cell_w = 10                                   # "▰▰▰▰▰ 100%"
    fixed = 2 + name_w + 2 + 5 + 2 + 3 * (cell_w + 2) + 8
    show_path = fixed + path_w + 2 <= width

    def cell(ok: int, total: int) -> str:
        """Helper function to render a single coverage cell for the compact list."""
        filled = round(5 * ok / total) if total else 0
        filled = min(5, max(filled, 1 if ok else 0))
        bar = f"{_coverage_color(ok, total)}{'▰' * filled}{R.GREY}{'▱' * (5 - filled)}{R.RESET}"
        return f"{bar} {str(_pct(ok, total)).rjust(3)}%"

    head = f"  {'PROJECT'.ljust(name_w)}  " + (f"{'PATH'.ljust(path_w)}  " if show_path else "") + \
           f"{'FILES'.rjust(5)}  " + "  ".join(k.upper().ljust(cell_w) for k in KIND_ORDER) + "  UPDATED"
    lines = [_t("status.knowledge_list_title", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD, GREY=R.GREY, projects=_plural(len(projects), 'project')),
             f"{R.GREY}{head}{R.RESET}"]
    for name, path, item in zip(names, paths, projects):
        row = f"  {R.BOLD}{R._truncate(name, name_w).ljust(name_w)}{R.RESET}  "
        if show_path:
            row += f"{R.GREY}{_tail(path, path_w).ljust(path_w)}{R.RESET}  "
        status = item.get("status")
        if not item.get("exists", True):
            row += _t("status.folder_missing", RED=R.RED, RESET=R.RESET)
        elif status:
            total = status["source_files"]
            row += f"{str(total).rjust(5)}  " + "  ".join(
                cell((status.get(k) or {}).get("ok", 0), total) for k in KIND_ORDER)
            row += f"  {R.GREY}{_ago(item.get('updated_at'), now)}{R.RESET}"
        else:
            row += f"{R.GREY}{'—'.rjust(5)}  {_plural(item.get('sources', 0), 'source').ljust(3 * (cell_w + 2) - 2)}"
            row += f"  {_ago(item.get('updated_at'), now)}{R.RESET}"
        lines.append(row)
    lines.append(_t("status.project_details_note", GREY=R.GREY, RESET=R.RESET))
    return "\n".join(lines)