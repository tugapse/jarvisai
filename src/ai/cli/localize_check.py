"""The ``ai localize check`` report: one line of totals, then what to fix grouped by file, each group
with the command that fixes it, and the informational parts last."""
import shutil
import textwrap
from typing import Any, Dict, Iterable, List, Optional

from ai.services.locale_service import LocaleService

INDENT = "  "
KEY_WIDTH = 36          # a key column wider than this pushes its text to the right of it
MAX_PER_GROUP = 25      # keys shown under one file before "+N more"


def _t(key: str, /, **kwargs: object) -> str:
    """Retrieves a translated string using a given key from the LocaleService.

    Args:
        key: The translation key to look up.
        **kwargs: Additional arguments to pass to the translation function.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.localize.{key}", **kwargs)


def _style() -> Any:
    """Initializes and returns the renderer object for styling output."""
    from ai.agents.chat_ui import renderer as R
    return R


def _width() -> int:
    """Determines the effective terminal width for formatting purposes."""
    return max(60, shutil.get_terminal_size((100, 24)).columns)


def _one_line(text: str, room: int) -> str:
    """
    Formats text onto a single line, representing newlines as '⏎', and truncates it
    to fit within the specified room width.

    Args:
        text: The input text potentially containing multiple lines.
        room: The maximum character width allowed for the output line.

    Returns:
        The formatted and truncated string.
    """
    flat = " ⏎ ".join(part.strip() for part in str(text).splitlines() if part.strip())
    if room < 4:
        return ""
    return flat if len(flat) <= room else flat[:room - 1] + "..."


def _group(items: Iterable[Dict[str, Any]], field: str) -> Dict[Any, List[Dict[str, Any]]]:
    """
    Groups a list of dictionaries based on the value of a specified field.

    Args:
        items: An iterable of dictionaries to group.
        field: The dictionary key whose values will be used for grouping.

    Returns:
        A dictionary where keys are the grouping values and values are lists of items belonging to that group.
    """
    out: Dict[Any, List[Dict[str, Any]]] = {}
    for item in items:
        out.setdefault(item.get(field), []).append(item)
    return out


def _wrap_keys(keys: List[str], indent: str, width: int) -> List[str]:
    """
    Wraps a list of keys into multiple lines, joining them with commas,
    and applies specified indentation.

    Args:
        keys: A list of strings (keys) to wrap.
        indent: The string used for indentation on each line.
        width: The maximum width for the wrapped lines.

    Returns:
        A list of strings, each representing a wrapped line.
    """
    return textwrap.wrap(", ".join(keys), width=width, initial_indent=indent, subsequent_indent=indent,
                         break_on_hyphens=False) or [indent]


class _Report:
    """
    Manages the construction and formatting of the localization check report for terminal output.
    """
    def __init__(self, width: int):
        """
        Initializes the report structure.

        Args:
            width: The terminal width to use for layout calculations.
        """
        self.R = _style()
        self.width = width
        self.lines: List[str] = []

    def title(self, text: str, count: int, note: Optional[str] = None, colour: Optional[str] = None) -> None:
        """
        Adds a section title to the report.

        Args:
            text: The main title text.
            count: The count associated with this section.
            note: An optional explanatory note displayed below the title.
            colour: An optional color string to apply to the title.
        """
        R = self.R
        head = f"\n{colour or R.RED}{R.BULLET}{R.RESET} {R.BOLD}{text}{R.RESET} {R.GREY}({count}){R.RESET}"
        self.lines.append(head)
        if note:
            for line in textwrap.wrap(note, width=self.width - 2):
                self.lines.append(f"{INDENT}{R.GREY}{line}{R.RESET}")

    def file(self, rel: Optional[str], count: int) -> None:
        """
        Adds a file header to the report, indicating the file path and the number of items in it.

        Args:
            rel: The relative path of the file. If None, a default status message is used.
            count: The number of items associated with this file.
        """
        R = self.R
        name = rel or _t("status.check_unknown_file")
        self.lines.append(f"\n{INDENT}{R.CYAN}{name}{R.RESET} {R.GREY}({count}){R.RESET}")

    def keyed(self, key: str, text: str, note: str = "") -> None:
        """
        Displays a single key/text pair, along with an optional note, formatted on one line.

        Args:
            key: The localization key.
            text: The translated text associated with the key.
            note: An optional reason or note about the key.
        """
        R = self.R
        indent = INDENT * 2
        pad = key.ljust(KEY_WIDTH) if len(key) < KEY_WIDTH else key + "  "
        room = self.width - len(indent) - len(pad)
        note = _one_line(note, max(0, room // 3 if text else room - 3)) if note else ""
        body = _one_line(text, room - (len(note) + 3 if note else 0)) if text else ""
        tail = f" · {note}" if note else ""
        self.lines.append(f"{indent}{pad}{body}{R.GREY}{tail}{R.RESET}")

    def plain(self, text: str, depth: int = 2, grey: bool = False) -> None:
        """
        Adds a block of plain text to the report, supporting indentation and optional grey styling.

        Args:
            text: The text content to display.
            depth: The level of indentation (number of INDENT strings).
            grey: If True, the text is rendered in grey color.
        """
        R = self.R
        indent = INDENT * depth
        for line in textwrap.wrap(text, width=self.width - len(indent)) or [""]:
            self.lines.append(f"{indent}{R.GREY}{line}{R.RESET}" if grey else f"{indent}{line}")

    def keys(self, keys: List[str], depth: int = 3) -> None:
        """
        Displays a list of keys, wrapped across multiple lines with specified indentation.

        Args:
            keys: A list of localization keys.
            depth: The indentation level for the keys.
        """
        self.lines.extend(_wrap_keys(keys, INDENT * depth, self.width))

    def command(self, text: str) -> None:
        """
        Displays a command suggestion, typically prefixed with '$' and styled in green.

        Args:
            text: The command string to display.
        """
        R = self.R
        self.lines.append(f"{INDENT * 2}{R.GREEN}$ {text}{R.RESET}")

    def more(self, count: int, depth: int = 2) -> None:
        """
        Displays an indicator that there are more items in the current group.

        Args:
            count: The number of remaining items not displayed.
            depth: The indentation level for the indicator message.
        """
        if count > 0:
            self.plain(_t("status.more_items_indicator", limit=count), depth, grey=True)


def _header(report: Dict[str, Any]) -> str:
    """
    Generates the top-level summary header for the report, including overall counts
    and language-specific statistics.

    Args:
        report: A dictionary containing all analysis results (failed, suspicious, languages, etc.).

    Returns:
        A string containing the formatted header line.
    """
    R = _style()
    parts = [_t("status.check_header", report=report["keys"])]
    counts = [
        (len(report["failed"]), "status.check_count_failed"),
        (len([s for s in report["suspicious"] if s.get("action") == "revert"]), "status.check_count_revert"),
        (len([s for s in report["suspicious"] if s.get("action") != "revert"]), "status.check_count_suspicious"),
        (len(report["rejected"]), "status.check_count_rejected"),
    ]
    parts += [_t(key, count=n) for n, key in counts if n]
    for lang, info in report["languages"].items():
        bits = [_t("status.check_count_missing", count=info["missing"])]
        if info["mismatched"]:
            bits.append(_t("status.check_count_to_fix", count=len(info["mismatched"])))
        if info["orphans"]:
            bits.append(_t("status.check_count_orphans", count=len(info["orphans"])))
        parts.append(f"{lang} " + ", ".join(bits))
    return f"{R.BOLD}{parts[0]}{R.RESET}" + "".join(f" {R.GREY}·{R.RESET} {p}" for p in parts[1:])


def _failed(out: _Report, items: List[Dict[str, Any]]) -> None:
    """
    Renders the section for files containing localization errors (failed checks).

    Args:
        out: The _Report instance to append output to.
        items: A list of dictionaries, each representing a failed file.
    """
    if not items:
        return
    out.title(_t("status.failed_files_title"), len(items), _t("status.check_failed_note"))
    for item in items:
        out.file(item["file"], 1)
        out.plain(str(item.get("error") or ""), depth=2, grey=True)
        out.command(f"ai localize extract --files {item['file']} --force")


def _flagged(out: _Report, items: List[Dict[str, Any]], action: str, title: str, note: str) -> None:
    """
    Renders sections for suspicious texts, grouped by file, suggesting an action (ignore or revert).

    Args:
        out: The _Report instance to append output to.
        items: A list of suspicious item dictionaries.
        action: The action to suggest (e.g., "ignore" or "revert").
        title: The title for this section.
        note: The note for this section.
    """
    if not items:
        return
    out.title(title, len(items), note)
    for rel, group in sorted(_group(items, "file").items(), key=lambda kv: kv[0] or ""):
        out.file(rel, len(group))
        for item in group[:MAX_PER_GROUP]:
            out.keyed(item.get("local_key") or item["key"], item.get("text") or "", item.get("reason") or "")
        out.more(len(group) - MAX_PER_GROUP)
        if rel:
            keys = " ".join(item.get("local_key") or item["key"] for item in group)
            out.command(f"ai localize {action} {rel} {keys}")


def _rejected(out: _Report, items: List[Dict[str, Any]]) -> None:
    """
    Renders the section for rejected localization entries, showing reasons for rejection.

    Args:
        out: The _Report instance to append output to.
        items: A list of dictionaries, each representing a rejected item.
    """
    if not items:
        return
    out.title(_t("status.rejected_title"), len(items), _t("status.check_rejected_note"), colour=out.R.GREY)
    for rel, group in sorted(_group(items, "file").items(), key=lambda kv: kv[0] or ""):
        out.file(rel, len(group))
        reasons = _group(group, "reason")
        for reason, same in reasons.items():
            if len(same) == 1:
                out.keyed(str(same[0].get("key")), "", str(reason or ""))
                continue
            out.plain(str(reason or ""), depth=2, grey=True)
            out.keys([str(item.get("key")) for item in same])
        out.command(f"ai localize extract --files {rel} --force")


def _languages(out: _Report, languages: Dict[str, Dict[str, Any]]) -> None:
    """
    Renders sections detailing localization status per language (mismatched, orphans, missing).

    Args:
        out: The _Report instance to append output to.
        languages: A dictionary mapping language codes to their localization status information.
    """
    for lang, info in languages.items():
        if info["mismatched"]:
            out.title(_t("status.translations_to_fix_title", lang=lang), len(info["mismatched"]),
                      _t("status.check_mismatched_note"))
            for reason, same in _group(info["mismatched"], "reason").items():
                out.plain(str(reason or ""), depth=1, grey=True)
                out.keys([item["key"] for item in same[:MAX_PER_GROUP * 4]], depth=2)
                out.more(len(same) - MAX_PER_GROUP * 4)
            out.command(f"ai localize translate --to {lang}")
        if info["orphans"]:
            out.title(_t("status.keys_with_no_source_title", lang=lang), len(info["orphans"]),
                      _t("status.check_orphans_note"), colour=out.R.GREY)
            out.keys(info["orphans"], depth=1)
        if info["missing"]:
            out.title(_t("status.check_missing_title", lang=lang), info["missing"], colour=out.R.GREY)
            out.command(f"ai localize translate --to {lang}")


def render_check(report: Dict[str, Any], width: Optional[int] = None) -> str:
    """
    Generates the complete, formatted string report from the analysis data.

    The report is ordered by urgency: Header -> Failed -> Revert Suspicious -> Ignore Suspicious -> Languages -> Rejected.

    Args:
        report: A dictionary containing all the results from the localization check.
        width: Optional. The terminal width to use for rendering; defaults to detected terminal size.

    Returns:
        A single string containing the entire formatted report.
    """
    out = _Report(width or _width())
    out.lines.append(_header(report))
    _failed(out, report["failed"])
    suspicious = report["suspicious"]
    _flagged(out, [s for s in suspicious if s.get("action") == "revert"], "revert",
             _t("status.check_revert_title"), _t("status.check_revert_note"))
    _flagged(out, [s for s in suspicious if s.get("action") != "revert"], "ignore",
             _t("status.suspicious_title"), _t("status.check_suspicious_note"))
    _languages(out, report["languages"])
    _rejected(out, report["rejected"])
    if len(out.lines) == 1:
        out.lines.append(_t("status.nothing_to_review"))
    return "\n".join(out.lines)