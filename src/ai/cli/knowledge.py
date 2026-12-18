"""``ai knowledge``: build and manage the project knowledge used by the agents, or ask about it."""
import argparse

from ai.cli import knowledge_query
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.knowledge.{key}", **kwargs)


NAME = "knowledge"
HELP = "Build, list or forget the project knowledge of this folder; ask about all your projects"

# The pipeline of the knowledge agent: knowledge and memory tools only, over every project.
QUERY_PIPELINE = "knowledge.json"
# Where --export copies the knowledge, relative to the project.
DEFAULT_EXPORT = ".agents/knowledge"
DESCRIPTION = (_t("help.knowledge_description") + "\n")

DEFAULTS = {
    "build_knowledge": None, "kb_mode": "changed", "kb_only": None, "kb_ext": None,
    "kb_files": None, "kb_max": 0, "kb_force": False, "kb_yes": False, "kb_export": None,
    "knowledge_list": False, "knowledge_list_scope": None, "knowledge_forget": None,
    "knowledge_sync": None, "sync_pull": False, "sync_push": False, "sync_remote_project": None,
    "sync_dry_run": False,
}

LEGACY = {
    "--build-knowledge": "ai knowledge build",
    "--kb-mode": "ai knowledge build --mode", "--kb-only": "ai knowledge build --only",
    "--kb-ext": "ai knowledge build --ext", "--kb-files": "ai knowledge build --files",
    "--kb-max": "ai knowledge build --max", "--kb-force": "ai knowledge build --force",
    "--knowledge-list": "ai knowledge list",
    "--knowledge-forget": "ai knowledge forget",
}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION [OPTIONS]")
    actions = add_actions(parser, "knowledge_command")

    build = add_command(actions, "build", _t("help.build_description"),
                        usage="%(prog)s [SRC] [OPTIONS]")
    build.add_argument("--model", "-md", type=str, help=_t("help.build_model_config"))
    build.add_argument("--local", action="store_true",
                       help=_t("help.build_load_model_here"))
    build.add_argument("build_knowledge", nargs="?", metavar="SRC", help=_t("help.build_source_root"))
    build.add_argument("--mode", dest="kb_mode", metavar="MODE",
                       help=_t("help.build_mode"))
    build.add_argument("--only", dest="kb_only", type=_kinds_arg, metavar="KINDS",
                       help=_t("help.build_kinds"))
    build.add_argument("--ext", dest="kb_ext", metavar="EXTS", help=_t("help.build_extensions"))
    build.add_argument("--files", dest="kb_files", metavar="FILES", help=_t("help.build_files"))
    build.add_argument("--max", dest="kb_max", type=int, metavar="N", help=_t("help.build_max_files"))
    build.add_argument("--force", dest="kb_force", action="store_true", help=_t("help.build_force_regenerate"))
    build.add_argument("--yes", "-y", dest="kb_yes", action="store_true",
                       help=_t("help.build_no_confirmation"))
    build.add_argument("--export", dest="kb_export", nargs="?", const=DEFAULT_EXPORT, metavar="DIR",
                       help=_t("help.build_export_info", DEFAULT_EXPORT=DEFAULT_EXPORT))
    build.add_argument("--no-export", dest="kb_export", action="store_const", const="",
                       help=_t("help.build_no_export"))
    build.set_defaults(build_knowledge="")

    listing = add_command(actions, "list", _t("help.list_folder_knowledge"),
                          usage="%(prog)s [all]")
    listing.add_argument("knowledge_list_scope", nargs="?", metavar="all",
                         help=_t("help.list_all_projects"))
    listing.set_defaults(knowledge_list=True)

    forget = add_command(actions, "forget", _t("help.forget_source_description"),
                         usage="%(prog)s SOURCE_ID")
    forget.add_argument("knowledge_forget", metavar="SOURCE_ID")

    sync = add_command(actions, "sync", _t("help.sync_server_description"),
                       description=_t("help.sync_operation_description"),
                       usage="%(prog)s SERVER [--pull | --push] [OPTIONS]")
    sync.add_argument("knowledge_sync", metavar="SERVER", help=_t("help.sync_server_address"))
    direction = sync.add_mutually_exclusive_group()
    direction.add_argument("--pull", dest="sync_pull", action="store_true", help=_t("help.sync_pull_only"))
    direction.add_argument("--push", dest="sync_push", action="store_true", help=_t("help.sync_push_only"))
    sync.add_argument("--remote-project", dest="sync_remote_project", metavar="PATH",
                      help=_t("help.sync_remote_project_folder"))
    sync.add_argument("--dry-run", dest="sync_dry_run", action="store_true", help=_t("help.sync_dry_run_only"))

    query = add_command(actions, "query",
                        _t("help.query_agent_description"),
                        description=_t("help.query_chat_description"),
                        parents=[parent], usage="%(prog)s [QUESTION...] [OPTIONS]")
    query.add_argument("query_words", nargs="*", metavar="QUESTION", action=_JoinMessage,
                       help=_t("help.query_question_prompt"))
    query.set_defaults(agent=True, pipeline=QUERY_PIPELINE)

    knowledge_query.register(actions)


class _JoinMessage(argparse.Action):
    """The words after ``ai knowledge query`` become the message (-m), so the agent run picks them up."""

    def __call__(self, parser, namespace, values, option_string=None):
        text = " ".join(values or []).strip()
        if text:
            namespace.msg = text


def _kinds_arg(value: str):
    """--only docs,knowledge -> ['docs', 'knowledge'] (argparse reports an unknown kind)."""
    from ai.modules.knowledge.builder import parse_kinds
    try:
        return parse_kinds(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def add_legacy(parser):
    parser.add_argument("--build-knowledge", nargs="?", const="", metavar="SRC", help=SUPPRESS)
    parser.add_argument("--kb-mode", metavar="MODE", help=SUPPRESS)
    parser.add_argument("--kb-only", type=_kinds_arg, help=SUPPRESS)
    parser.add_argument("--kb-ext", metavar="EXTS", help=SUPPRESS)
    parser.add_argument("--kb-files", metavar="FILES", help=SUPPRESS)
    parser.add_argument("--kb-max", type=int, metavar="N", help=SUPPRESS)
    parser.add_argument("--kb-force", action="store_true", help=SUPPRESS)
    parser.add_argument("--knowledge-list", action="store_true", help=SUPPRESS)
    parser.add_argument("--knowledge-forget", metavar="SOURCE_ID", help=SUPPRESS)


# --- handlers -----------------------------------------------------------------------

def registry_command(prog, args, directory_manager) -> None:
    """
    ``ai knowledge list [all]``: this folder's knowledge (or every project's, one line each).
    ``ai knowledge forget ID``: removes a registered source for the current folder.
    """
    import os
    import sys
    import ai.functions as func
    if not (getattr(args, "knowledge_list", False) or getattr(args, "knowledge_forget", None)):
        return
    from ai.modules.knowledge.registry import KnowledgeRegistry
    registry = KnowledgeRegistry()
    project = os.getcwd()

    if getattr(args, "knowledge_forget", None):
        if registry.remove_source(project, args.knowledge_forget):
            func.out(_t("error.knowledge_source_forgotten", knowledge_forget=args.knowledge_forget, project=project), level="INFO")
        else:
            func.error(_t("error.knowledge_source_not_registered", knowledge_forget=args.knowledge_forget, project=project))
            sys.exit(1)
        sys.exit(0)

    from ai.cli import knowledge_view as view
    scope = getattr(args, "knowledge_list_scope", None)
    if scope not in (None, "all"):
        func.error(_t("error.unknown_list_scope", scope=scope))
        sys.exit(2)
    if scope == "all":
        func.out(view.render_projects([project_summary(registry, key, entry)
                                       for key, entry in sorted(registry.projects().items())]))
    else:
        func.out(view.render_project(project_details(registry, project)))
    sys.exit(0)


def _build_status(registry, project: str, entry: dict):
    """KnowledgeBuilder.status for a project built by the app, else None."""
    import os
    if not (entry or {}).get("build") or not os.path.isdir(project):
        return None
    from ai.modules.knowledge.builder import KnowledgeBuilder, resolve_build_config
    return KnowledgeBuilder(resolve_build_config(project, registry)).status(limit=0)


def project_details(registry, project: str) -> dict:
    """What ``ai knowledge list`` shows for one project."""
    import os
    from ai.modules.knowledge.builder import resolve_build_config
    entry = registry.get(project)
    status = _build_status(registry, project, entry)
    export = resolve_build_config(project, registry).export_dir if status else None
    sources = [{"id": str(s.get("id")), "kind": s.get("kind", "auto"), "path": s.get("path", ""),
                "exists": os.path.exists(s.get("path", ""))} for s in entry.get("sources", []) if isinstance(s, dict)]
    return {"project": os.path.normpath(project), "status": status, "export": export, "sources": sources}


def project_summary(registry, project: str, entry: dict) -> dict:
    """One line of ``ai knowledge list all``."""
    import os
    return {"project": project, "exists": os.path.isdir(project), "status": _build_status(registry, project, entry),
            "sources": len(entry.get("sources") or []), "updated_at": entry.get("updated_at")}


def build(prog, args, directory_manager) -> None:
    """
    --build-knowledge [SRC]: shows the files the build will touch, asks for confirmation (unless
    --yes), then generates docs and component knowledge with the model, registers the output as
    this folder's knowledge and exits. The model is loaded only after the answer.
    """
    import os
    import sys
    import ai.functions as func
    from ai.cli import knowledge_view as view
    from ai.services.process_manager import ProcessManager
    if getattr(args, "build_knowledge", None) is None:
        return
    module = prog.modules["knowledge"] if prog.modules else None
    if module is None:
        view.busy.stop()
        func.error(_t("error.knowledge_module_disabled"))
        sys.exit(1)
    service = module.get_instance().service
    project = os.getcwd()
    files = [f.strip() for f in (args.kb_files or "").split(",") if f.strip()] or None
    overrides = {
        "source_root": args.build_knowledge or None,
        "extensions": [args.kb_ext] if args.kb_ext else None,
        "kinds": args.kb_only,
        "export_dir": getattr(args, "kb_export", None),
    }
    options = dict(mode=args.kb_mode, files=files, max_files=args.kb_max or None, force=args.kb_force)
    view.busy.start(_t("status.looking_for_files"))   # keeps the spinner from the start, if any
    view.busy.update(_t("status.looking_for_files"))
    ProcessManager.set_state("activity", _t("status.looking_for_files_lower"))
    try:
        preview = service.preview(project, **options, **overrides)
    except Exception as e:
        view.busy.stop()
        func.error(_t("error.knowledge_build_failed", e=e))
        sys.exit(1)
    view.busy.stop()

    if not preview["files"] and preview.get("orphans"):
        # Nothing to generate, but the outputs of deleted or moved sources still go (after a yes).
        func.out(view.render_summary(preview, project, "files" if files else (args.kb_mode or "changed")))
        if not getattr(args, "kb_yes", False):
            ProcessManager.set_state("activity", _t("status.waiting_for_confirmation"))
            if not confirm(view.render_question(preview)):
                sys.exit(1)
        try:
            pruned = service.prune(project, **overrides)
        except Exception as e:
            func.error(_t("error.knowledge_cleanup_failed", e=e))
            sys.exit(1)
        func.out("\n" + view.render_pruned(pruned["removed"]))
        if pruned.get("export"):
            func.out(view.render_export(pruned["export"]))
        sys.exit(0)
    if not preview["files"]:
        func.out(view.render_nothing_to_do(preview))
        if overrides["export_dir"] is not None:
            # --export / --no-export with nothing to build: still copy (or just forget the folder).
            try:
                export = service.export(project, **overrides)
            except Exception as e:
                func.error(_t("error.knowledge_export_failed", e=e))
                sys.exit(1)
            if export:
                func.out(view.render_export(export))
        sys.exit(0)
    func.out(view.render_summary(preview, project, "files" if files else (args.kb_mode or "changed")))
    if not getattr(args, "kb_yes", False):
        ProcessManager.set_state("activity", _t("status.waiting_for_confirmation"))
        if not confirm(view.render_question(preview)):
            sys.exit(1)

    if not prog.llm:
        func.error(_t("error.no_model_loaded"))
        sys.exit(1)
    live = sys.stdout.isatty()
    from ai.services.progress_eta import Progress
    run = Progress(preview["calls"])
    last = {}

    def progress(event):
        if event["event"] != "start":
            last["step"] = run.finish(event.get("seconds", 0))
        ProcessManager.set_state("activity", view.render_activity(event, last.get("step")))
        if event["event"] == "start":
            if live:
                sys.stdout.write("\r\033[2K" + view.render_live(event))
                sys.stdout.flush()
            return
        if live:
            sys.stdout.write("\r\033[2K")
        line = view.render_progress(event, last.get("step"))
        if line:
            func.out(line)

    func.out("")
    try:
        report = service.build(project, llm=prog.llm, on_progress=progress, **options, **overrides)
    except Exception as e:
        func.error(_t("error.knowledge_build_failed", e=e))
        sys.exit(1)
    func.out(view.render_done(report))
    sys.exit(0 if not report["failed"] else 2)


def confirm(question: str, ask=input, interactive=None) -> bool:
    """Shows ``question`` and reads y/n; without a terminal nobody can answer, so it is a no."""
    import sys
    import ai.functions as func
    from ai.agents.chat_ui import renderer as R
    func.out(question)
    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if not interactive:
        func.out(("  " + _t("warn.no_terminal_to_ask", RED=R.RED, RESET=R.RESET)))
        return False
    try:
        answer = ask("  › ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer in ("y", "yes", "s", "sim"):
        return True
    func.out(("  " + _t("warn.cancelled_action", GREY=R.GREY, RESET=R.RESET)))
    return False


def sync_command(prog, args, directory_manager) -> None:
    """``ai knowledge sync SERVER``: exchanges the current folder's knowledge with another server."""
    import os
    import sys
    import ai.functions as func
    if not getattr(args, "knowledge_sync", None):
        return
    from ai.modules.knowledge.builder import KINDS, KnowledgeService
    from ai.modules.knowledge.sync import SyncError, sync_with
    from ai.services.remote_server import RemoteServer, RemoteServerError
    pull = not getattr(args, "sync_push", False)
    push = not getattr(args, "sync_pull", False)
    remote = RemoteServer(args.knowledge_sync)
    try:
        report = sync_with(remote, KnowledgeService(config=getattr(prog, "config", None)), os.getcwd(),
                           pull=pull, push=push, remote_project=getattr(args, "sync_remote_project", None),
                           dry_run=getattr(args, "sync_dry_run", False), on_progress=func.out)
    except (SyncError, RemoteServerError) as e:
        func.error(str(getattr(e, "detail", e)))
        sys.exit(1)

    def line(counts):
        total = sum(counts.values())
        return f"{total} file{'' if total == 1 else 's'}" + (f" ({', '.join(f'{k} {counts[k]}' for k in KINDS if counts[k])})" if total else "")

    verb = _t("status.sync_verb") if report["dry_run"] else "were"
    if pull:
        func.out(_t("status.sync_pull_copied", url=remote.url, report=line(report['pull']), verb=verb))
    if push:
        func.out(_t("status.sync_push_copied", url=remote.url, report=line(report['push']), verb=verb))
    if report.get("removed_here"):
        func.out(_t("status.source_removed_here", report=report['removed_here'], verb=verb))
    if sum(report.get("removed_there", {}).values()) and not report.get("removed_there_error"):
        func.out(_t("status.source_removed_there", url=remote.url, report=line(report['removed_there']), verb=verb))
    sys.exit(0)


MAINTENANCE = (registry_command, sync_command, knowledge_query.query_command)
# Needs the loaded model (see ai.cli.run_after_model).
AFTER_MODEL = (build,)
