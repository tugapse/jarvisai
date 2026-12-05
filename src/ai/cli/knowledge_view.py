"""
How `ai knowledge build` looks in the terminal: the agent TUI's card, bullets and closing rule.
Pure functions returning ANSI strings, so they can be tested without a terminal.
"""

import atexit
import os
import sys
import threading
from typing import Any, Dict, List, Optional

from ai.agents.chat_ui import renderer as R
from ai.agents.terminal_ui import TerminalUI

class Busy:
    """
    An animated one-line status ("✻ Preparing the knowledge build…") while there is nothing else
    to show. Only on a terminal; stop() clears the line so the next output starts clean.
    """

    def __init__(self, stream=None, interval: float = 0.1):
        self.stream = stream
        self.interval = interval
        self.text = ""
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._thread is not None

    def _out(self):
        return self.stream or sys.stdout

    def start(self, text: str) -> None:
        self.text = text
        if self.active or not self._out().isatty():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._spin, name="knowledge-busy", daemon=True)
        self._thread.start()
        atexit.register(self.stop)

    def update(self, text: str) -> None:
        self.text = text

    def _spin(self) -> None:
        frame = 0
        while not self._stop.is_set():
            with self._lock:
                if self._stop.is_set():
                    break
                spinner = R.SPINNER_FRAMES[frame % len(R.SPINNER_FRAMES)]
                out = self._out()
                out.write(f"\r\033[2K  {TerminalUI.PRIMARY}{spinner}{R.RESET} {R.GREY}{self.text}…{R.RESET}")
                out.flush()
            frame += 1
            self._stop.wait(self.interval)

    def stop(self) -> None:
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
STATUS_LABEL = {"missing": "new", "outdated": "changed", "error": "failed before", "ok": "up to date"}


def _home(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path and path.startswith(home) else path


def _tail(text: str, limit: int) -> str:
    """Long paths keep their end, the part that tells them apart."""
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _reason(item: Dict[str, Any]) -> str:
    """Why a file is planned: the status of the kinds it gets (new, changed, failed before)."""
    labels = []
    for kind in item["kinds"]:
        label = STATUS_LABEL.get(item["status"].get(kind, ""), "")
        if label == "up to date":
            label = "forced"
        if label and label not in labels:
            labels.append(label)
    return ", ".join(labels)


def render_summary(preview: Dict[str, Any], project: str, mode: str, width: Optional[int] = None) -> str:
    """The card with where the build reads and writes, then the files it will touch."""
    inner = min((width or R.terminal_width()) - 2, 76) - 2
    title = f" {TerminalUI.PRIMARY}✻{R.RESET} {R.BOLD}JARVIS{R.RESET} {R.GREY}knowledge build{R.RESET} "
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
    lines = [R.render_card(title, rows, inner)]

    files: List[Dict[str, Any]] = preview["files"]
    kinds = {}
    for item in files:
        for kind in item["kinds"]:
            kinds[kind] = kinds.get(kind, 0) + 1
    split = " · ".join(f"{kind} {n}" for kind, n in sorted(kinds.items()))
    lines.append(f"\n{R.GREEN}{R.BULLET}{R.RESET} {R.BOLD}{_plural(len(files), 'file')}{R.RESET} to process"
                 f" {R.GREY}· {_plural(preview['calls'], 'model call')}{f' ({split})' if split else ''}{R.RESET}")
    name_width = min(max((len(i["file"]) for i in files[:MAX_LISTED]), default=0), inner - 30)
    for n, item in enumerate(files[:MAX_LISTED]):
        prefix = f"  {R.GREY}{R.ELBOW}{R.RESET}  " if n == 0 else "     "
        name = R._truncate(item["file"], name_width).ljust(name_width)
        lines.append(f"{prefix}{name}  {R.CYAN}{', '.join(item['kinds'])}{R.RESET}  {R.GREY}{_reason(item)}{R.RESET}")
    if len(files) > MAX_LISTED:
        lines.append(f"     {R.GREY}… +{len(files) - MAX_LISTED} more{R.RESET}")
    if preview.get("remaining"):
        lines.append(f"  {R.GREY}{_plural(preview['remaining'], 'more file')} left for a later run (--max).{R.RESET}")
    return "\n".join(lines)


def render_nothing_to_do(preview: Dict[str, Any]) -> str:
    return (f"\n{R.GREEN}✓{R.RESET} Knowledge is up to date {R.GREY}· {_home(preview.get('output') or '')}"
            f" (--mode all regenerates it){R.RESET}")


def render_question(preview: Dict[str, Any]) -> str:
    """The approval box's look: what will happen, then the keys."""
    files = len(preview["files"])
    head = (f"\n{TerminalUI.WARN}?{R.RESET} {R.BOLD}Build knowledge{R.RESET} for {_plural(files, 'file')}"
            f" {R.GREY}({_plural(preview['calls'], 'model call')}, writes to the output folder){R.RESET}")
    return f"{head}\n  {R.GREEN}y{R.RESET} build   {R.RED}n{R.RESET} cancel"


class Eta:
    """
    Two estimates of the time left, in minutes, from the model calls still to make:

    - ``files``: the average of the calls so far (seconds the builder measured per file and kind);
    - ``session``: the wall time since the previous finished call, times the calls left. It follows
      what the build waits for right now, e.g. a free slot on a server busy with other models.
    """

    def __init__(self, calls: int, clock=None):
        import time
        self.calls = max(0, int(calls or 0))
        self.clock = clock or time.time
        self.finished = 0
        self.model_seconds = 0.0
        self.last = self.clock()

    def finish(self, seconds: float) -> Dict[str, float]:
        """Records a finished call (done or failed) and returns {"files", "session"} (minutes left)."""
        now = self.clock()
        gap, self.last = now - self.last, now
        self.finished += 1
        self.model_seconds += float(seconds or 0)
        left = max(0, self.calls - self.finished)
        return {"files": self.model_seconds / self.finished * left / 60, "session": gap * left / 60}


def render_progress(event: Dict[str, Any], eta: Optional[Dict[str, float]] = None) -> Optional[str]:
    """One line per finished file and kind (the start of each one is shown by the live line)."""
    where = f"{R.GREY}[{event['index']}/{event['total']}]{R.RESET}"
    label = f"{event['kind']:<9} {event['file']}"
    if event["event"] == "done":
        eta = (f" · ETA {eta['files']:.1f}m · session {eta['session']:.1f}m"
               if eta and (eta.get("files") or eta.get("session")) else "")
        return f"{R.GREEN}{R.BULLET}{R.RESET} {where} {label} {R.GREY}{event['seconds']}s{eta}{R.RESET}"
    if event["event"] == "failed":
        return (f"{R.RED}{R.BULLET}{R.RESET} {where} {label}\n"
                f"  {R.GREY}{R.ELBOW}  {R.RED}{R._truncate(str(event.get('error')), 90)}{R.RESET}")
    return None


def render_activity(event: Dict[str, Any], eta: Optional[Dict[str, float]] = None) -> str:
    """The build's progress as one plain line for the process registry (``ai ps``)."""
    text = f"[{event['index']}/{event['total']}] {event['kind']} {event['file']}"
    if event["event"] == "failed":
        text += " (failed)"
    left = max((eta or {}).get("files") or 0, (eta or {}).get("session") or 0)
    if left:
        text += f" · ~{left:.0f}m left" if left >= 1 else " · <1m left"
    return text


def render_live(event: Dict[str, Any]) -> str:
    """The line shown while a file is being generated."""
    return (f"{TerminalUI.PRIMARY}{R.SPINNER_FRAMES[0]} {event['kind']} {event['file']}…{R.RESET} "
            f"{R.GREY}({event['index']}/{event['total']}){R.RESET}")


def render_done(report: Dict[str, Any], width: Optional[int] = None) -> str:
    """The closing rule, like the end of an agent turn."""
    failed = len(report["failed"])
    if report.get("cancelled"):
        color, label = R.RED, "✗ Interrupted"
    elif failed:
        color, label = R.RED, f"✗ {_plural(failed, 'file')} failed"
    else:
        color, label = R.GREEN, "✓ Done in"
    stats = [R.format_duration(report["seconds"]), _plural(len(report["done"]), "file")]
    if report.get("remaining"):
        stats.append(f"{report['remaining']} remaining")
    sep = " " if label.endswith(" in") else " · "
    text = f" {color}{label}{R.RESET}{R.GREY}{sep}{' · '.join(stats)} "
    width = min((width or R.terminal_width()) - 1, 100)
    rule = "─" * max(3, width - 3 - R.visible_len(text))
    out = f"\n{R.GREY}──{text}{rule}{R.RESET}\n  {R.GREY}output: {_home(report.get('output') or '')}{R.RESET}"
    export = report.get("export")
    if export:
        out += "\n" + render_export(export)
    return out


def render_export(export: Dict[str, Any]) -> str:
    """One line about the copy of the knowledge into the project."""
    path = _home(export.get("path") or "")
    if export.get("error"):
        return f"  {R.RED}export to {path} failed: {export['error']}{R.RESET}"
    return (f"  {R.GREY}copied to: {path} ({_plural(export.get('copied', 0), 'file')} copied, "
            f"{export.get('removed', 0)} removed){R.RESET}")
