"""How the direct knowledge lookups look in the terminal (``ai knowledge search|show|links|doc|symbol``
and the knowledge shell). Pure functions returning ANSI strings, so they can be tested without a terminal.
"""

import os
from typing import Any, Dict, List, Optional

from ai.agents.chat_ui import renderer as R
from ai.agents.terminal_ui import TerminalUI
from ai.services.locale_service import LocaleService

MAX_SYMBOLS = 6
MAX_SECTIONS = 4
MAX_LINKS = 40


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.knowledge_results_view.{key}", **kwargs)


def _width(width: Optional[int]) -> int:
    return min(width or R.terminal_width(), 120)


def _home(path: Optional[str]) -> str:
    if not path:
        return ""
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def _label(key: str) -> str:
    """A grey field label, padded so the values line up."""
    return f"{R.GREY}{_t(key).ljust(10)}{R.RESET}"


def _header(text: str) -> str:
    return f"{R.GREEN}{R.BULLET}{R.RESET} {R.BOLD}{text}{R.RESET}"


def _elbow_list(items: List[str]) -> List[str]:
    """Items under a header, the first one with the elbow."""
    return [(f"  {R.GREY}{R.ELBOW}{R.RESET}  " if n == 0 else "     ") + item for n, item in enumerate(items)]


# ---------------------------------------------------------------- search

def render_hits(hits: List[Dict[str, Any]], query: str, semantic: bool = False,
                project: Optional[str] = None, width: Optional[int] = None) -> str:
    """
    Numbered search results: path, kind and score, the summary, matching doc sections and symbols.
    The numbers are the references ``show 3`` / ``:show 3`` accept.
    """
    width = _width(width)
    mode = _t("label.mode_semantic") if semantic else _t("label.mode_keyword")
    scope = project or _t("label.all_projects")
    if not hits:
        return (_t("status.no_results", GREY=R.GREY, RESET=R.RESET, BULLET=R.BULLET, query=query, scope=scope)
                + "\n" + _t("status.no_results_hint", GREY=R.GREY, RESET=R.RESET))
    lines = [_t("status.results_header", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD, GREY=R.GREY,
                count=len(hits), query=query, scope=scope, mode=mode)]
    num_width = len(str(len(hits)))
    pad = " " * (num_width + 4)
    for n, hit in enumerate(hits, 1):
        kind = hit.get("kind") or ""
        score = hit.get("score")
        score_text = f"  {R.GREY}{score:.2f}{R.RESET}" if isinstance(score, (int, float)) else ""
        stale = f"  {R.RED}{_t('label.stale')}{R.RESET}" if hit.get("stale") else ""
        lines.append("")
        lines.append(f"  {TerminalUI.PRIMARY}{str(n).rjust(num_width)}{R.RESET}  {R.BOLD}{hit.get('path', '')}{R.RESET}"
                     f"  {R.CYAN}{kind}{R.RESET}{score_text}{stale}")
        summary = hit.get("summary") or ""
        if summary:
            lines.append(f"{pad}{R._truncate(summary, max(20, width - len(pad) - 1))}")
        for section in (hit.get("sections") or [])[:MAX_SECTIONS]:
            heading = section.get("heading") or ""
            snippet = section.get("snippet") or ""
            text = f"§ {heading}" + (f" — {snippet}" if snippet else "")
            lines.append(f"{pad}{R.GREY}{R._truncate(text, max(20, width - len(pad) - 1))}{R.RESET}")
        symbols = [s.get("name", "") for s in (hit.get("symbols") or []) if s.get("name")]
        if symbols:
            shown = ", ".join(symbols[:MAX_SYMBOLS]) + (f" +{len(symbols) - MAX_SYMBOLS}" if len(symbols) > MAX_SYMBOLS else "")
            lines.append(f"{pad}{R.GREY}{_t('label.symbols')}: {R.RESET}{R._truncate(shown, max(20, width - len(pad) - 12))}")
    lines.append("")
    lines.append(_t("status.results_next_hint", GREY=R.GREY, RESET=R.RESET))
    return "\n".join(lines)


# ---------------------------------------------------------------- component card

def render_component(card: Dict[str, Any], width: Optional[int] = None) -> str:
    """The knowledge card of a file (or a doc page): summary, symbols, dependencies both ways, doc."""
    width = _width(width)
    project = card.get("project") or ""
    path = card.get("path") or ""
    title = f"{project}:{path}" if project else path
    lines = [_header(title) + (f"  {R.CYAN}{card.get('type') or card.get('kind') or ''}{R.RESET}")]
    rows = []
    if card.get("file"):
        rows.append(f"{_label('label.file')} {_home(card['file'])}")
    if card.get("title"):
        rows.append(f"{_label('label.title')} {card['title']}")
    if card.get("stale"):
        rows.append(f"{R.RED}{_t('status.stale_note')}{R.RESET}")
    lines.extend(_elbow_list(rows))
    if card.get("summary"):
        lines.append("")
        lines.extend(R._indent(_wrap(card["summary"], width - 4), "  ").splitlines())

    symbols = card.get("symbols") or []
    if symbols:
        lines.append("")
        lines.append(_header(_t("label.symbols_count", count=len(symbols))))
        kind_width = min(12, max(len(s.get("kind") or "") for s in symbols))
        items = []
        for s in symbols:
            sig = R._truncate(s.get("signature") or s.get("name", ""), max(30, width // 2))
            desc = s.get("description") or ""
            text = f"{R.CYAN}{(s.get('kind') or '').ljust(kind_width)}{R.RESET} {sig}"
            room = width - len(sig) - kind_width - 10
            if desc and room > 15:
                text += f"  {R.GREY}{R._truncate(desc, room)}{R.RESET}"
            items.append(text)
        lines.extend(_elbow_list(items))

    for key, label in (("uses", "label.uses"), ("used_by", "label.used_by"),
                       ("references", "label.references"), ("referenced_by", "label.referenced_by")):
        values = card.get(key) or []
        if values:
            lines.append("")
            lines.append(_header(f"{_t(label)} ({len(values)})"))
            lines.extend(_elbow_list([str(v) for v in values[:MAX_LINKS]]))
            if len(values) > MAX_LINKS:
                lines.append(f"     {R.GREY}… +{len(values) - MAX_LINKS}{R.RESET}")

    extras = []
    if card.get("environment_variables"):
        extras.append(f"{_label('label.env_vars')} {', '.join(card['environment_variables'])}")
    if card.get("external_dependencies"):
        extras.append(f"{_label('label.external')} {', '.join(card['external_dependencies'])}")
    if card.get("has_side_effects"):
        extras.append(f"{_label('label.side_effects')} {_t('label.yes')}")
    if card.get("doc"):
        doc = card["doc"]
        extras.append(f"{_label('label.doc')} {doc.get('path', '')}  {R.GREY}"
                      f"{_t('label.sections_count', count=len(doc.get('sections') or []))}{R.RESET}")
    elif card.get("sections"):
        extras.append(f"{_label('label.sections')} {', '.join(card['sections'][:8])}")
    if card.get("same_name"):
        extras.append(f"{_label('label.same_name')} {', '.join(card['same_name'])}")
    if card.get("also_in"):
        extras.append(f"{_label('label.also_in')} {', '.join(card['also_in'])}")
    if extras:
        lines.append("")
        lines.extend(_elbow_list(extras))
    return "\n".join(lines)


def _wrap(text: str, width: int) -> str:
    import textwrap
    return "\n".join(textwrap.fill(p, width=max(30, width)) for p in str(text).splitlines() if p.strip())


# ---------------------------------------------------------------- links, docs, symbols

def render_links(res: Dict[str, Any]) -> str:
    """The dependency graph around a file: what it uses (out) and what uses it (in), with the relation."""
    title = f"{res.get('project')}:{res.get('path')}" if res.get("project") else str(res.get("path", ""))
    lines = [_header(title)]
    for key, label in (("uses", "label.uses"), ("used_by", "label.used_by")):
        if key not in res:
            continue
        edges = res.get(key) or []
        lines.append("")
        lines.append(_header(f"{_t(label)} ({len(edges)})"))
        if not edges:
            lines.append(f"  {R.GREY}{R.ELBOW}  {_t('label.none')}{R.RESET}")
            continue
        rel_width = max(len(e.get("relation", "")) for e in edges)
        lines.extend(_elbow_list([f"{R.CYAN}{e.get('relation', '').ljust(rel_width)}{R.RESET}  {e.get('path', '')}"
                                  for e in edges[:MAX_LINKS]]))
        if len(edges) > MAX_LINKS:
            lines.append(f"     {R.GREY}… +{len(edges) - MAX_LINKS}{R.RESET}")
    return "\n".join(lines)


def render_doc(res: Dict[str, Any], width: Optional[int] = None) -> str:
    """A doc's section list and overview, or the text of one section."""
    width = _width(width)
    project = res.get("project")
    path = res.get("path", "")
    title = f"{project}:{path}" if project else path
    lines = [_header(title)]
    if res.get("error"):
        lines.append(f"  {R.RED}{_t('error.section_not_found')}{R.RESET}")
    if res.get("section"):
        lines.append(f"  {R.GREY}§{R.RESET} {R.BOLD}{res['section']}{R.RESET}")
        lines.append("")
        lines.extend(R._indent(_wrap(res.get("text", ""), width - 4), "  ").splitlines())
        if res.get("truncated"):
            lines.append(f"  {R.GREY}{_t('status.truncated')}{R.RESET}")
        return "\n".join(lines)
    if res.get("title"):
        lines.append(f"  {R.GREY}{R.ELBOW}{R.RESET}  {res['title']}")
    if res.get("overview"):
        lines.append("")
        lines.extend(R._indent(_wrap(res["overview"], width - 4), "  ").splitlines())
    sections = res.get("sections") or []
    if sections:
        lines.append("")
        lines.append(_header(_t("label.sections_count", count=len(sections))))
        lines.extend(_elbow_list(sections))
        lines.append("")
        lines.append(_t("status.doc_section_hint", GREY=R.GREY, RESET=R.RESET))
    return "\n".join(lines)


def render_symbols(matches: List[Dict[str, Any]], name: str, width: Optional[int] = None) -> str:
    """Where a symbol is defined and what it does."""
    width = _width(width)
    if not matches:
        return _t("status.no_symbol", GREY=R.GREY, RESET=R.RESET, BULLET=R.BULLET, name=name)
    lines = [_t("status.symbols_header", GREEN=R.GREEN, BULLET=R.BULLET, RESET=R.RESET, BOLD=R.BOLD,
                count=len(matches), name=name)]
    kind_width = min(12, max(len(m.get("kind") or "") for m in matches))
    pad = " " * (kind_width + 3)
    for m in matches:
        lines.append("")
        lines.append(f"  {R.CYAN}{(m.get('kind') or '').ljust(kind_width)}{R.RESET} {R.BOLD}{m.get('symbol', '')}{R.RESET}"
                     f"  {R.GREY}{m.get('project', '')}:{m.get('path', '')}{R.RESET}")
        if m.get("signature"):
            lines.append(f"{pad}{R._truncate(m['signature'], max(30, width - len(pad) - 1))}")
        if m.get("description"):
            lines.extend(R._indent(_wrap(m["description"], width - len(pad) - 1), pad).splitlines())
        if m.get("returns"):
            lines.append(f"{pad}{R.GREY}{_t('label.returns')}:{R.RESET} {R._truncate(m['returns'], width - len(pad) - 12)}")
        if m.get("raises"):
            lines.append(f"{pad}{R.GREY}{_t('label.raises')}:{R.RESET} {', '.join(map(str, m['raises']))}")
    return "\n".join(lines)


def render_projects(projects: List[Dict[str, Any]], current: Optional[str] = None) -> str:
    """The loaded projects, one line each, the current scope marked."""
    if not projects:
        return _t("status.no_projects", GREY=R.GREY, RESET=R.RESET)
    width = max(len(p["project"]) for p in projects)
    lines = [_header(_t("label.projects_count", count=len(projects)))]
    items = []
    for p in projects:
        mark = f"  {TerminalUI.PRIMARY}●{R.RESET}" if p["project"] == current else ""
        counts = _t("label.project_counts", components=p.get("components", 0), docs=p.get("docs", 0),
                    symbols=p.get("symbols", 0))
        items.append(f"{p['project'].ljust(width)}  {R.GREY}{counts}  {_home(p.get('path'))}{R.RESET}{mark}")
    lines.extend(_elbow_list(items))
    return "\n".join(lines)


def render_not_found(ref: str) -> str:
    return _t("error.not_found", RED=R.RED, RESET=R.RESET, GREY=R.GREY, ref=ref)


def render_no_doc(ref: str) -> str:
    return _t("error.no_doc", RED=R.RED, RESET=R.RESET, GREY=R.GREY, ref=ref)


def render_unknown_project(name: str, projects: List[Dict[str, Any]]) -> str:
    names = ", ".join(p["project"] for p in projects) or "-"
    return _t("error.unknown_project", RED=R.RED, RESET=R.RESET, GREY=R.GREY, name=name, projects=names)


def render_empty_knowledge() -> str:
    return _t("error.no_knowledge", RED=R.RED, RESET=R.RESET, GREY=R.GREY)
