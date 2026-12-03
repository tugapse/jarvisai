"""
Text views of long-term memory for people (``ai memory`` and the agent chat's ``/memory``).

Pure functions over the records of VectorMemory.list_memories / get_memory / conflict_groups /
consolidate; they return ANSI strings.
"""

from typing import Any, Dict, List

from ai.modules.vector_memory.vector_memory import STATUS_ACTIVE, memory_date, short_id

RESET = "\033[0m"
BOLD = "\033[1m"
GREY = "\033[38;5;245m"
GREEN = "\033[38;5;108m"
RED = "\033[38;5;167m"
YELLOW = "\033[38;5;179m"
CYAN = "\033[38;5;110m"

STATUS_COLORS = {"active": GREEN, "superseded": YELLOW, "expired": GREY, "forgotten": RED}


def _clip(text: str, width: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[: width - 1] + "…"


def render_row(record: Dict[str, Any], width: int = 100, show_status: bool = False) -> str:
    """'m-1a2b3c4d  2026-11-14  decision         text' (status and staleness when relevant)."""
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
    if not records:
        return f"{GREY}No memories.{RESET}"
    lines = [f"{BOLD}{title}{RESET} {GREY}({len(records)}){RESET}"]
    lines += [render_row(r, width, show_status) for r in records]
    return "\n".join(lines)


def render_detail(record: Dict[str, Any]) -> str:
    rows = [
        ("id", f"{short_id(record['id'])}  {GREY}{record['id']}{RESET}"),
        ("kind", record.get("type", "")),
        ("status", f"{STATUS_COLORS.get(record.get('status'), GREY)}{record.get('status')}{RESET}"),
        ("written", memory_date(record.get("created_at"))),
        ("last used", memory_date(record.get("last_accessed_at"))),
        ("source", record.get("source", "")),
    ]
    if record.get("superseded_by"):
        rows.append(("replaced by", short_id(record["superseded_by"])))
    if record.get("stale"):
        rows.append(("stale", f"{YELLOW}changed since: {', '.join(record['stale'])}{RESET}"))
    out = [f"  {GREY}{label:<12}{RESET}{value}" for label, value in rows]
    out += ["", f"  {record.get('content', '')}"]
    return "\n".join(out)


def render_groups(groups: List[List[Dict[str, Any]]], width: int = 100) -> str:
    """Groups of similar memories (possible conflicts), oldest first in each group."""
    if not groups:
        return f"{GREY}No groups of similar memories: nothing to consolidate.{RESET}"
    lines = [f"{BOLD}Similar memories{RESET} {GREY}({len(groups)} group(s); the newest is last; "
             f"'ai memory consolidate' or /compact resolves them){RESET}"]
    for n, group in enumerate(groups, 1):
        lines.append(f"\n{BOLD}{n}.{RESET}")
        lines += ["  " + render_row(r, width - 2) for r in group]
    return "\n".join(lines)


def render_consolidation(report: Dict[str, Any], dry_run: bool = False) -> str:
    if not report.get("groups"):
        return f"{GREY}No groups of similar memories: nothing to consolidate.{RESET}"
    if not report.get("changed"):
        return f"{GREY}{report['groups']} group(s) checked: everything still holds.{RESET}"
    lines = []
    for detail in report.get("details", []):
        lines.append(f"{GREY}before:{RESET}")
        lines += [f"  {RED}- {_clip(t, 110)}{RESET}" for t in detail["before"]]
        lines.append(f"{GREY}after:{RESET}")
        lines += [f"  {GREEN}+ {_clip(t, 110)}{RESET}" for t in detail["after"]]
        lines.append("")
    if dry_run:
        lines.append(f"{YELLOW}Dry run: nothing changed. {report['changed']} of {report['groups']} group(s) would change.{RESET}")
    else:
        lines.append(f"{GREEN}{report['changed']} of {report['groups']} group(s) consolidated:{RESET} "
                     f"{report['stored']} new, {report['superseded']} marked out of date (ai memory restore ID undoes it).")
    return "\n".join(lines)
