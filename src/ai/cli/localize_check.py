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
    return LocaleService.get_instance().get(f"cli.localize.{key}", **kwargs)


def _style():
    from ai.agents.chat_ui import renderer as R
    return R


def _width() -> int:
    return max(60, shutil.get_terminal_size((100, 24)).columns)


def _one_line(text: str, room: int) -> str:
    """``text`` on one line (newlines shown as ⏎), cut to ``room`` characters."""
    flat = " ⏎ ".join(part.strip() for part in str(text).splitlines() if part.strip())
    if room < 4:
        return ""
    return flat if len(flat) <= room else flat[:room - 1] + "…"


def _group(items: Iterable[Dict[str, Any]], field: str) -> Dict[Any, List[Dict[str, Any]]]:
    out: Dict[Any, List[Dict[str, Any]]] = {}
    for item in items:
        out.setdefault(item.get(field), []).append(item)
    return out


def _wrap_keys(keys: List[str], indent: str, width: int) -> List[str]:
    return textwrap.wrap(", ".join(keys), width=width, initial_indent=indent, subsequent_indent=indent,
                         break_on_hyphens=False) or [indent]


class _Report:
    def __init__(self, width: int):
        self.R = _style()
        self.width = width
        self.lines: List[str] = []

    def title(self, text: str, count: int, note: Optional[str] = None, colour: Optional[str] = None) -> None:
        R = self.R
        head = f"\n{colour or R.RED}{R.BULLET}{R.RESET} {R.BOLD}{text}{R.RESET} {R.GREY}({count}){R.RESET}"
        self.lines.append(head)
        if note:
            for line in textwrap.wrap(note, width=self.width - 2):
                self.lines.append(f"{INDENT}{R.GREY}{line}{R.RESET}")

    def file(self, rel: Optional[str], count: int) -> None:
        R = self.R
        name = rel or _t("status.check_unknown_file")
        self.lines.append(f"\n{INDENT}{R.CYAN}{name}{R.RESET} {R.GREY}({count}){R.RESET}")

    def keyed(self, key: str, text: str, note: str = "") -> None:
        """``key  text · note`` on one line, cut to the terminal."""
        R = self.R
        indent = INDENT * 2
        pad = key.ljust(KEY_WIDTH) if len(key) < KEY_WIDTH else key + "  "
        room = self.width - len(indent) - len(pad)
        note = _one_line(note, max(0, room // 3 if text else room - 3)) if note else ""
        body = _one_line(text, room - (len(note) + 3 if note else 0)) if text else ""
        tail = f" · {note}" if note else ""
        self.lines.append(f"{indent}{pad}{body}{R.GREY}{tail}{R.RESET}")

    def plain(self, text: str, depth: int = 2, grey: bool = False) -> None:
        R = self.R
        indent = INDENT * depth
        for line in textwrap.wrap(text, width=self.width - len(indent)) or [""]:
            self.lines.append(f"{indent}{R.GREY}{line}{R.RESET}" if grey else f"{indent}{line}")

    def keys(self, keys: List[str], depth: int = 3) -> None:
        self.lines.extend(_wrap_keys(keys, INDENT * depth, self.width))

    def command(self, text: str) -> None:
        R = self.R
        self.lines.append(f"{INDENT * 2}{R.GREEN}$ {text}{R.RESET}")

    def more(self, count: int, depth: int = 2) -> None:
        if count > 0:
            self.plain(_t("status.more_items_indicator", limit=count), depth, grey=True)


def _header(report: Dict[str, Any]) -> str:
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
    if not items:
        return
    out.title(_t("status.failed_files_title"), len(items), _t("status.check_failed_note"))
    for item in items:
        out.file(item["file"], 1)
        out.plain(str(item.get("error") or ""), depth=2, grey=True)
        out.command(f"ai localize extract --files {item['file']} --force")


def _flagged(out: _Report, items: List[Dict[str, Any]], action: str, title: str, note: str) -> None:
    """Suspicious texts grouped by file, each group ending with its ``ignore``/``revert`` command."""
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
    """The report of ``LocalizeEngine.check`` for the terminal: most urgent first."""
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

