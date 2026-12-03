"""``ai memory``: look at, clean up and consolidate the long-term memory of this folder."""
from ai.cli.base import add_actions, add_command

NAME = "memory"
HELP = "List, search, forget or consolidate the long-term memory of this folder"
DESCRIPTION = """Long-term memory: what the agents remembered while working in this folder
(or the global memory, with LTM_SCOPE=global).

  ai memory list                   active memories, newest first
  ai memory list --all             also superseded, expired and forgotten ones
  ai memory search "database"      memories about a subject, best first
  ai memory show m-1a2b3c4d        one memory in full
  ai memory forget m-1a2b3c4d      stop recalling it (kept; --delete removes it)
  ai memory restore m-1a2b3c4d     make a superseded/expired/forgotten memory current again
  ai memory conflicts              groups of similar memories that may disagree
  ai memory consolidate            resolve them with the model (--dry-run: only show)
"""

DEFAULTS = {
    "memory_action": None, "memory_refs": [], "memory_query": None, "memory_all": False,
    "memory_kind": None, "memory_limit": 0, "memory_delete": False, "memory_dry_run": False,
    "memory_max_groups": 10,
}

LEGACY = {}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION [OPTIONS]")
    actions = add_actions(parser, "memory_action")

    listing = add_command(actions, "list", "Active memories, newest first", usage="%(prog)s [OPTIONS]")
    listing.add_argument("--all", "-a", dest="memory_all", action="store_true",
                         help="Also superseded, expired and forgotten memories")
    listing.add_argument("--kind", "-k", dest="memory_kind", metavar="KIND",
                         help="Only this kind (decision, user_preference, fact, episode, reflection...)")
    listing.add_argument("--limit", "-n", dest="memory_limit", type=int, metavar="N", help="At most N (default 50)")

    search = add_command(actions, "search", "Memories about a subject, best first", usage="%(prog)s TEXT...")
    search.add_argument("memory_query", nargs="+", metavar="TEXT")
    search.add_argument("--kind", "-k", dest="memory_kind", metavar="KIND", help="Only this kind")

    show = add_command(actions, "show", "One memory in full", usage="%(prog)s ID")
    show.add_argument("memory_refs", nargs=1, metavar="ID")

    forget = add_command(actions, "forget", "Stop recalling memories (they are kept, marked forgotten)",
                         usage="%(prog)s ID... [--delete]")
    forget.add_argument("memory_refs", nargs="+", metavar="ID")
    forget.add_argument("--delete", dest="memory_delete", action="store_true", help="Delete them for good")

    restore = add_command(actions, "restore", "Make memories current again", usage="%(prog)s ID...")
    restore.add_argument("memory_refs", nargs="+", metavar="ID")

    add_command(actions, "conflicts", "Groups of similar memories that may disagree", usage="%(prog)s")

    consolidate = add_command(actions, "consolidate",
                              "Resolve groups of similar memories with the model (newest wins)",
                              usage="%(prog)s [--dry-run] [OPTIONS]")
    consolidate.add_argument("--dry-run", dest="memory_dry_run", action="store_true",
                             help="Ask the model and show the result, change nothing")
    consolidate.add_argument("--max", dest="memory_max_groups", type=int, metavar="N",
                             help="At most N groups (default 10)")
    consolidate.add_argument("--model", "-md", type=str, help="Model config to consolidate with (default: MODEL_CONFIG_NAME)")
    consolidate.add_argument("--local", action="store_true",
                             help="Load the model here even if a JARVIS server on this machine could run it")


def add_legacy(parser):
    pass


# --- handlers -----------------------------------------------------------------------

def memory_command(prog, args, directory_manager) -> None:
    """``ai memory ACTION``: runs once the program (and its memory, opened for this folder) is set up."""
    import sys
    import ai.functions as func
    action = getattr(args, "memory_action", None)
    if not action:
        return
    ltm = getattr(prog, "vector_memory", None)
    if ltm is None:
        func.error("Long-term memory is disabled or not installed (VECTOR_MEMORY_ENABLED, ai install).")
        sys.exit(1)
    try:
        code = run_action(ltm, args, func.out)
    except Exception as e:
        func.error(f"Memory: {e}")
        code = 1
    sys.exit(code)


def run_action(ltm, args, out) -> int:
    """Does one ``ai memory`` action on ``ltm`` and prints with ``out``; returns the exit code."""
    from ai.agents.chat_ui.renderer import terminal_width
    from ai.modules.vector_memory import memory_view as view
    from ai.modules.vector_memory.vector_memory import short_id

    action = args.memory_action
    width = terminal_width()
    kinds = [args.memory_kind] if getattr(args, "memory_kind", None) else None
    refs = [r for ref in (args.memory_refs or []) for r in str(ref).replace(",", " ").split()]

    if action == "list":
        records = ltm.list_memories(kinds=kinds, include_inactive=args.memory_all, limit=args.memory_limit or 50)
        out(view.render_list(records, "All memories (newest first)" if args.memory_all else "Memories (newest first)",
                             width, show_status=args.memory_all))
        return 0
    if action == "search":
        query = " ".join(args.memory_query or [])
        hits = ltm.search(query, top_k=args.memory_limit or 10, types=kinds, touch=False)
        out(view.render_list([{**h, "status": "active"} for h in hits], f"Memories about '{query}'", width))
        return 0
    if action == "show":
        record = ltm.get_memory(refs[0]) if refs else None
        if not record:
            out(f"No memory '{refs[0] if refs else ''}'.")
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
            out(f"Not found: {', '.join(unknown)}")
        return 0 if done else 1
    if action == "conflicts":
        out(view.render_groups(ltm.conflict_groups(), width))
        return 0
    if action == "consolidate":
        out("Consolidating long-term memory with the model...")
        report = ltm.consolidate(max_groups=args.memory_max_groups or 10, dry_run=args.memory_dry_run)
        out(view.render_consolidation(report, dry_run=args.memory_dry_run))
        return 0
    return 1


AFTER_MODEL = (memory_command,)
