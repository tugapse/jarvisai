"""Text views of long-term memory for people (``ai memory`` and the agent chat's ``/memory``).

Pure functions over the records of VectorMemory.list_memories / get_memory / conflict_groups /
consolidate; they return ANSI strings.
"""

from typing import Any, Dict, List

from ai.modules.vector_memory.vector_memory import STATUS_ACTIVE, memory_date, short_id
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.vector_memory.memory_view.{key}", **kwargs)


RESET = "\033[0m"
BOLD = "\033[1m"
GREY = "\033[38;5;245m"
GREEN = "\033[38;5;108m"
RED = "\033[38;5;167m"
YELLOW = "\033[38;5;179m"
CYAN = "\033[38;5;110m"

STATUS_COLORS = {"active": GREEN, "superseded": YELLOW, "expired": GREY, "forgotten": RED}


def _clip(text: str, width: int) -> str:
    """
    Clips a string to a specified width, ensuring it ends with '...' if truncated.

    Args:
        text: The string to clip.
        width: The maximum allowed width.

    Returns:
        The clipped string.
    """
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[: width - 1] + "..."


def render_row(record: Dict[str, Any], width: int = 100, show_status: bool = False) -> str:
    """
    Renders a single memory record as a formatted ANSI string row.

    Args:
        record: A dictionary containing the memory record data.
        width: The total width allocated for the row output.
        show_status: If True, displays the memory status tag.

    Returns:
        A string representing the formatted row.
    """
    status = record.get("status") or STATUS_ACTIVE
    head = f"{CYAN}{short_id(record['id'])}{RESET}  {GREY}{memory_date(record.get('created_at')) or '          '}{RESET}  " \
           f"{record.get('type', ''):<21}"
    tags = []
    if show_status or status != STATUS_ACTIVE:
        tags.append(f"{STATUS_COLORS.get(status, GREY)}{status}{RESET}")
    if record.get("stale"):
        tags.append(f"{YELLOW}stale: {', '.join(record['stale'][:2])}{RESET}")
    tag_text = (" " + " ".join(f"[{t}]" for t in tags)) if tags else ""
    room = max(20, width - 45 - (len(", ".join(record.get("stale") or [])) + 20 if tags else 0))
    return f"{head} {_clip(record.get('content', ''), room)}{tag_text}"


def render_list(records: List[Dict[str, Any]], title: str = "Memories", width: int = 100,
                show_status: bool = False) -> str:
    """
    Renders a list of memory records as a formatted output block.

    Args:
        records: A list of memory record dictionaries.
        title: The title to display above the list.
        width: The total width allocated for the list output.
        show_status: If True, displays the memory status tag for each row.

    Returns:
        A string containing the title and all rendered rows.
    """
    if not records:
        return f"{GREY}No memories.{RESET}"
    lines = [f"{BOLD}{title}{RESET} {GREY}({len(records)}){RESET}"]
    lines += [render_row(r, width, show_status) for r in records]
    return "\n".join(lines)


def render_detail(record: Dict[str, Any]) -> str:
    """
    Renders the detailed view of a single memory record.

    Args:
        record: A dictionary containing the memory record data.

    Returns:
        A string representing the detailed view, including metadata and content.
    """
    rows = [
        ("id", f"{short_id(record['id'])}  {GREY}{record['id']}{RESET}"),
        ("kind", record.get("type", "")),
        ("status", f"{STATUS_COLORS.get(record.get('status'), GREY)}{record.get('status')}{RESET}"),
        ("written", memory_date(record.get("created_at"))),
        (_t("label.last_used"), memory_date(record.get("last_accessed_at"))),
        ("source", record.get("source", "")),
    ]
    if record.get("superseded_by"):
        rows.append((_t("label.replaced_by"), short_id(record["superseded_by"])))
    if record.get("stale"):
        rows.append(("stale", _t("warn.stale_since", YELLOW=YELLOW, record=', '.join(record['stale']), RESET=RESET)))
    out = [f"  {GREY}{label:<12}{RESET}{value}" for label, value in rows]
    out += ["", f"  {record.get('content', '')}"]
    return "\n".join(out)


def render_groups(groups: List[List[Dict[str, Any]]], width: int = 100) -> str:
    """
    Renders groups of similar memories, typically indicating potential conflicts.

    Args:
        groups: A list where each element is a list of similar memory records.
        width: The total width allocated for the rendering.

    Returns:
        A string representing the grouped memories, ordered oldest first within each group.
    """
    if not groups:
        return _t("status.no_groups", GREY=GREY, RESET=RESET)
    lines = [_t("group.similar_memories", BOLD=BOLD, RESET=RESET, GREY=GREY, groups=len(groups))]
    for n, group in enumerate(groups, 1):
        lines.append(f"\n{BOLD}{n}.{RESET}")
        lines += ["  " + render_row(r, width - 2) for r in group]
    return "\n".join(lines)


def render_consolidation(report: Dict[str, Any], dry_run: bool = False) -> str:
    """
    Renders a report detailing memory consolidation actions (changes, merges, etc.).

    Args:
        report: A dictionary containing the consolidation report data, including groups, changes, etc.
        dry_run: If True, displays a dry-run status instead of final consolidation status.

    Returns:
        A string detailing the consolidation process.
    """
    if not report.get("groups"):
        return _t("status.no_groups", GREY=GREY, RESET=RESET)
    if not report.get("changed"):
        return _t("status.no_changes", GREY=GREY, report=report['groups'], RESET=RESET)
    lines = []
    for detail in report.get("details", []):
        lines.append(f"{GREY}before:{RESET}")
        lines += [f"  {RED}- {_clip(t, 110)}{RESET}" for t in detail["before"]]
        lines.append(f"{GREY}after:{RESET}")
        lines += [f"  {GREEN}+ {_clip(t, 110)}{RESET}" for t in detail["after"]]
        lines.append("")
    if dry_run:
        lines.append(_t("status.dry_run", YELLOW=YELLOW, report=report['changed'], report1=report['groups'], RESET=RESET))
    else:
        lines.append(_t("status.consolidated", GREEN=GREEN, report=report['changed'], report1=report['groups'], RESET=RESET, report2=report['stored'], report3=report['superseded']))
    return "\n".join(lines)