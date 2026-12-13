"""ai memory: look at, clean up and consolidate the long-term memory of this folder."""
from ai.cli.base import add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string from the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.memory.{key}", **kwargs)


NAME = "memory"
HELP = _t("help.memory_list")
DESCRIPTION = (_t("help.memory_description") + "\n")

DEFAULTS = {
    "memory_action": None, "memory_refs": [], "memory_query": None, "memory_all": False,
    "memory_kind": None, "memory_limit": 0, "memory_delete": False, "memory_dry_run": False,
    "memory_max_groups": 10,
}

LEGACY = {}


def register(subparsers, parent):
    """
    Registers the 'memory' command and its subcommands with the parser.

    Args:
        subparsers: The subparsers object to register the command under.
        parent: The parent object (likely the main CLI parser).
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION [OPTIONS]")
    actions = add_actions(parser, "memory_action")

    listing = add_command(actions, "list", "Active memories, newest first", usage="%(prog)s [OPTIONS]")
    listing.add_argument("--all", "-a", dest="memory_all", action="store_true",
                         help=_t("help.memory_list_all"))
    listing.add_argument("--kind", "-k", dest="memory_kind", metavar="KIND",
                         help=_t("help.memory_kind"))
    listing.add_argument("--limit", "-n", dest="memory_limit", type=int, metavar="N", help=_t("help.memory_limit"))

    search = add_command(actions, "search", _t("help.memory_search"), usage="%(prog)s TEXT...")
    search.add_argument("memory_query", nargs="+", metavar="TEXT")
    search.add_argument("--kind", "-k", dest="memory_kind", metavar="KIND", help=_t("help.memory_kind_search"))

    show = add_command(actions, "show", _t("help.memory_show"), usage="%(prog)s ID")
    show.add_argument("memory_refs", nargs=1, metavar="ID")

    forget = add_command(actions, "forget", _t("help.memory_forget"),
                         usage="%(prog)s ID... [--delete]")
    forget.add_argument("memory_refs", nargs="+", metavar="ID")
    forget.add_argument("--delete", dest="memory_delete", action="store_true", help=_t("help.memory_delete"))

    restore = add_command(actions, "restore", _t("help.memory_restore"), usage="%(prog)s ID...")
    restore.add_argument("memory_refs", nargs="+", metavar="ID")

    add_command(actions, "conflicts", _t("help.memory_conflicts"), usage="%(prog)s")

    consolidate = add_command(actions, "consolidate",
                              _t("help.memory_consolidate"),
                              usage="%(prog)s [--dry-run] [OPTIONS]")
    consolidate.add_argument("--dry-run", dest="memory_dry_run", action="store_true",
                             help=_t("help.memory_dry_run"))
    consolidate.add_argument("--max", dest="memory_max_groups", type=int, metavar="N",
                             help=_t("help.memory_max_groups"))
    consolidate.add_argument("--model", "-md", type=str, help=_t("help.memory_model"))
    consolidate.add_argument("--local", action="store_true",
                             help=_t("help.memory_local"))


def add_legacy(parser):
    """
    Adds legacy memory functionality to the parser if necessary.

    Args:
        parser: The parser object to add legacy commands to.
    """
    pass


# --- handlers -----------------------------------------------------------------------

def memory_command(prog, args, directory_manager) -> None:
    """
    Entry point for the 'ai memory' command.

    This function executes the specified memory action after ensuring the vector memory
    system is initialized for the current directory.

    Args:
        prog: The program object, expected to contain the vector_memory instance.
        args: The parsed arguments containing the memory action and options.
        directory_manager: The manager responsible for directory operations.

    Returns:
        None. Exits the program with the appropriate status code.
    """
    import sys
    import ai.functions as func
    action = getattr(args, "memory_action", None)
    if not action:
        return
    ltm = getattr(prog, "vector_memory", None)
    if ltm is None:
        func.error(_t("error.memory_disabled"))
        sys.exit(1)
    try:
        code = run_action(ltm, args, func.out)
    except Exception as e:
        func.error(_t("error.memory_exception", e=e))
        code = 1
    sys.exit(code)


def run_action(ltm, args, out) -> int:
    """
    Executes a specific memory action on the provided Long-Term Memory (LTM) instance.

    Args:
        ltm: The initialized vector_memory object.
        args: The parsed command-line arguments.
        out: The output stream object.

    Returns:
        int: The exit code of the executed action (0 for success, non-zero for failure).
    """
    from ai.agents.chat_ui.renderer import terminal_width
    from ai.modules.vector_memory import memory_view as view
    from ai.modules.vector_memory.vector_memory import short_id

    action = args.memory_action
    width = terminal_width()
    kinds = [args.memory_kind] if getattr(args, "memory_kind", None) else None
    refs = [r for ref in (args.memory_refs or []) for r in str(ref).replace(",", " ").split()]

    if action == "list":
        records = ltm.list_memories(kinds=kinds, include_inactive=args.memory_all, limit=args.memory_limit or 50)
        out(view.render_list(records, _t("status.list_all") if args.memory_all else _t("status.list_normal"),
                             width, show_status=args.memory_all))
        return 0
    if action == "search":
        query = " ".join(args.memory_query or [])
        hits = ltm.search(query, top_k=args.memory_limit or 10, types=kinds, touch=False)
        out(view.render_list([{**h, "status": "active"} for h in hits], _t("status.search_query", query=query), width))
        return 0
    if action == "show":
        record = ltm.get_memory(refs[0]) if refs else None
        if not record:
            out(_t("error.memory_not_found", value1=refs[0] if refs else ''))
            return 1
        out(view.render_detail(record))
        return 0
    if action in ("forget", "restore"):
        if action == "forget":
            done, unknown = ltm.forget(refs, delete=args.memory_delete)
            verb = "Deleted" if args.memory_delete else "Forgotten"
        else:
            done, unknown = ltm.restore(refs)
            verb = "Restored"
        if done:
            out(f"{verb}: {', '.join(short_id(i) for i in done)}")
        if unknown:
            out(_t("error.memory_not_found_unknown", value1=', '.join(unknown)))
        return 0 if done else 1
    if action == "conflicts":
        out(view.render_groups(ltm.conflict_groups(), width))
        return 0
    if action == "consolidate":
        out(_t("status.consolidating"))
        report = ltm.consolidate(max_groups=args.memory_max_groups or 10, dry_run=args.memory_dry_run)
        out(view.render_consolidation(report, dry_run=args.memory_dry_run))
        return 0
    return 1


AFTER_MODEL = (memory_command,)