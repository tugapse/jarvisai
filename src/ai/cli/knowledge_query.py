"""
Direct knowledge lookups, no agent and no model: ``ai knowledge search|show|links|doc|symbol|shell``.

Registered under the ``knowledge`` command group (ai/cli/knowledge.py). The handler runs as a
maintenance command: it loads the registered projects' knowledge, answers and exits.
"""

import argparse
import json

from ai.cli.base import add_command
from ai.services.locale_service import LocaleService

ACTION = "knowledge_query_action"
DEFAULT_TOP = 8


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.knowledge_query.{key}", **kwargs)


def _common(parser: argparse.ArgumentParser, top: bool = False) -> None:
    parser.add_argument("--project", "-P", dest="kq_project", metavar="NAME", help=_t("help.project"))
    parser.add_argument("--keyword", dest="kq_keyword", action="store_true", help=_t("help.keyword"))
    if top:
        parser.add_argument("--top", "-n", dest="kq_top", type=int, metavar="N", help=_t("help.top"))
    parser.add_argument("--json", dest="kq_json", action="store_true", help=_t("help.json"))


def register(actions) -> None:
    """Adds the direct lookup sub-commands to the ``knowledge`` group's ``actions``."""
    search = add_command(actions, "search", _t("help.search"), usage="%(prog)s TEXT... [OPTIONS]")
    search.add_argument("kq_words", nargs="+", metavar="TEXT", help=_t("help.search_text"))
    _common(search, top=True)
    search.set_defaults(**{ACTION: "search"})

    show = add_command(actions, "show", _t("help.show"), usage="%(prog)s PATH [OPTIONS]")
    show.add_argument("kq_ref", metavar="PATH", help=_t("help.path"))
    _common(show)
    show.set_defaults(**{ACTION: "show"})

    links = add_command(actions, "links", _t("help.links"), usage="%(prog)s PATH [--in | --out] [OPTIONS]")
    links.add_argument("kq_ref", metavar="PATH", help=_t("help.path"))
    direction = links.add_mutually_exclusive_group()
    direction.add_argument("--in", dest="kq_direction", action="store_const", const="in", help=_t("help.links_in"))
    direction.add_argument("--out", dest="kq_direction", action="store_const", const="out", help=_t("help.links_out"))
    _common(links)
    links.set_defaults(**{ACTION: "links"})

    doc = add_command(actions, "doc", _t("help.doc"), usage="%(prog)s PATH [SECTION...] [OPTIONS]")
    doc.add_argument("kq_ref", metavar="PATH", help=_t("help.path"))
    doc.add_argument("kq_section", nargs="*", metavar="SECTION", help=_t("help.section"))
    _common(doc)
    doc.set_defaults(**{ACTION: "doc"})

    symbol = add_command(actions, "symbol", _t("help.symbol"), usage="%(prog)s NAME [OPTIONS]")
    symbol.add_argument("kq_ref", metavar="NAME", help=_t("help.symbol_name"))
    _common(symbol)
    symbol.set_defaults(**{ACTION: "symbol"})

    shell = add_command(actions, "shell", _t("help.shell"), description=_t("help.shell_description"),
                        usage="%(prog)s [OPTIONS]")
    shell.add_argument("--project", "-P", dest="kq_project", metavar="NAME", help=_t("help.project"))
    shell.add_argument("--keyword", dest="kq_keyword", action="store_true", help=_t("help.keyword"))
    shell.add_argument("--top", "-n", dest="kq_top", type=int, metavar="N", help=_t("help.top"))
    shell.set_defaults(**{ACTION: "shell"})


# --- handler ------------------------------------------------------------------------

def query_command(prog, args, directory_manager) -> None:
    """Runs a direct lookup (or the shell) and exits; does nothing for other commands."""
    import sys
    import ai.functions as func
    action = getattr(args, ACTION, None)
    if not action:
        return
    explorer = _open(prog, args)
    if explorer is None:
        sys.exit(1)
    if action == "shell":
        from ai.cli.knowledge_shell import KnowledgeShell
        KnowledgeShell(explorer, out=func.out).run()
        sys.exit(0)
    code = run_lookup(explorer, action, args, func.out)
    sys.exit(code)


def _open(prog, args):
    """Loads the knowledge (with a spinner on a terminal); None, after an error, when there is nothing to query."""
    import ai.functions as func
    from ai.cli import knowledge_results_view as view
    from ai.cli.knowledge_view import Busy
    from ai.modules.knowledge.explorer import KnowledgeExplorer, open_knowledge
    module = prog.modules["knowledge"] if getattr(prog, "modules", None) else None
    project = getattr(args, "kq_project", None)
    busy = Busy()
    busy.start(_t("status.loading"))
    try:
        kb = open_knowledge(module, use_vectors=False if getattr(args, "kq_keyword", False) else None,
                            project=project, config=getattr(prog, "config", None))
    except Exception as e:
        busy.stop()
        func.error(_t("error.load_failed", e=e))
        return None
    busy.stop()
    if not kb.has_sources():
        if project:
            everything = open_knowledge(module, use_vectors=False, config=getattr(prog, "config", None))
            func.out(view.render_unknown_project(project, everything.projects()))
        else:
            func.out(view.render_empty_knowledge())
        return None
    return KnowledgeExplorer(kb, project=project, top_k=getattr(args, "kq_top", None) or DEFAULT_TOP)


def run_lookup(explorer, action: str, args, out) -> int:
    """One lookup: prints the result (rendered, or JSON with --json). Returns the exit code."""
    from ai.cli import knowledge_results_view as view
    as_json = getattr(args, "kq_json", False)
    ref = getattr(args, "kq_ref", "") or ""

    if action == "search":
        query = " ".join(getattr(args, "kq_words", None) or [])
        hits = explorer.search(query)
        if as_json:
            out(_json({"query": query, "project": explorer.project, "semantic": explorer.semantic(), "results": hits}))
        else:
            out(view.render_hits(hits, query, semantic=explorer.semantic(), project=explorer.project))
        return 0

    if action == "symbol":
        matches = explorer.symbol(ref)
        out(_json({"name": ref, "matches": matches}) if as_json else view.render_symbols(matches, ref))
        return 0 if matches else 1

    if action == "show":
        res = explorer.show(ref)
        render, missing = view.render_component, view.render_not_found
    elif action == "links":
        res = explorer.links(ref, getattr(args, "kq_direction", None) or "both")
        render, missing = view.render_links, view.render_not_found
    elif action == "doc":
        res = explorer.doc(ref, " ".join(getattr(args, "kq_section", None) or []) or None)
        render, missing = view.render_doc, view.render_no_doc
    else:
        return 2
    if as_json:
        out(_json(res))
    else:
        out(render(res) if res else missing(ref))
    return 0 if res and not res.get("error") else 1


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)
