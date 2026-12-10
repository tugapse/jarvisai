"""``ai localize``: extract the user-facing strings of a project, translate them, and put lookups in the code."""
import argparse

from ai.cli.base import add_actions, add_command

NAME = "localize"
HELP = "Extract, translate and inject the user-facing strings of this project (catalogs per language)"
DESCRIPTION = """Localization in three steps, driven by the project's profile (.agents/locale.json):

  ai localize status                     files per step, keys, translations per language
  ai localize extract                    strings of new/changed files -> source language catalog
  ai localize extract --files cli/x.py   only these files (relative to the profile's src)
  ai localize inject --dry-run           show the code changes, write nothing
  ai localize inject                     replace the extracted strings by lookups
  ai localize translate --to pt-PT       missing keys of the catalogs, in that language

Each step only takes files that need it (--mode missing | changed | all); --max N stops early.
"""

DEFAULTS = {
    "localize_action": None, "localize_status": False, "loc_ignore_file": None, "loc_ignore_keys": [], "loc_files": None, "loc_max": 0, "loc_mode": "changed",
    "loc_force": False, "loc_reset": False, "loc_dry_run": False, "loc_to": None, "loc_show_diff": False,
}

LEGACY = {}

MODEL_ACTIONS = ("extract", "inject", "translate")


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION [OPTIONS]")
    actions = add_actions(parser, "localize_action")

    status = add_command(actions, "status", "Files per step, keys and translations per language", usage="%(prog)s")
    status.set_defaults(localize_status=True)   # runs without loading a model (main.py maintenance keys)

    check = add_command(actions, "check", "What to review: rejected and suspicious strings, translation problems",
                        usage="%(prog)s")
    check.set_defaults(localize_status=True)

    ignore = add_command(actions, "ignore", "Drop extracted strings that are not user-facing (before inject)",
                         usage="%(prog)s FILE KEY...")
    ignore.add_argument("loc_ignore_file", metavar="FILE", help="Source file, relative to the profile's src")
    ignore.add_argument("loc_ignore_keys", nargs="+", metavar="KEY")
    ignore.set_defaults(localize_status=True)

    def common(command, files_help="Only these files, comma separated, relative to the profile's src; patterns allowed (cli/*)"):
        command.add_argument("--model", "-md", type=str, help="Model config to use (default: MODEL_CONFIG_NAME)")
        command.add_argument("--local", action="store_true",
                             help="Load the model here even if a JARVIS server on this machine could run it")
        command.add_argument("--files", dest="loc_files", metavar="FILES", help=files_help)
        command.add_argument("--max", dest="loc_max", type=int, metavar="N", help="Stop after N files (or batches)")

    extract = add_command(actions, "extract", "Strings of the source files -> source language catalog",
                          usage="%(prog)s [OPTIONS]")
    common(extract)
    extract.add_argument("--mode", dest="loc_mode", metavar="MODE", help="missing | changed (default) | all")
    extract.add_argument("--force", dest="loc_force", action="store_true",
                         help="Also files that are up to date or localized by hand")
    extract.add_argument("--reset", dest="loc_reset", action="store_true",
                         help="First remove the keys the file's last extraction added (all languages), then extract")

    inject = add_command(actions, "inject", "Replace the extracted strings by catalog lookups",
                         usage="%(prog)s [OPTIONS]")
    common(inject)
    inject.add_argument("--mode", dest="loc_mode", metavar="MODE", help="missing | changed (default) | all")
    inject.add_argument("--dry-run", dest="loc_dry_run", action="store_true", help="Show the changes, write nothing")
    inject.add_argument("--diff", dest="loc_show_diff", action="store_true", help="Show each file's diff")

    translate = add_command(actions, "translate", "Translate the missing keys of the catalogs",
                            usage="%(prog)s [--to LANGS] [OPTIONS]")
    common(translate, "Only the catalogs of these source files, comma separated")
    translate.add_argument("--to", dest="loc_to", metavar="LANGS",
                           help="Target languages, comma separated (default: the profile's languages)")


def add_legacy(parser: argparse.ArgumentParser) -> None:
    pass


# --- handlers -----------------------------------------------------------------------

def _engine(llm=None, on_progress=None):
    import os
    from ai.modules.localize.engine import LocalizeEngine
    from ai.modules.localize.profile import LocaleProfile
    llm_call = None
    if llm is not None:
        from ai.modules.knowledge.builder import default_llm_call
        llm_call = default_llm_call(llm)
    return LocalizeEngine(LocaleProfile.load(os.getcwd()), llm_call=llm_call, on_progress=on_progress)


def status_command(prog, args, directory_manager) -> None:
    """``status`` and ``ignore``: no model needed."""
    import sys
    import ai.functions as func
    from ai.modules.localize.profile import ProfileError
    action = getattr(args, "localize_action", None)
    if action not in ("status", "ignore", "check"):
        return
    try:
        engine = _engine()
        if action == "status":
            func.out(render_summary(engine.summary()))
            sys.exit(0)
        if action == "check":
            report = engine.check()
            func.out(render_check(report))
            problems = report["failed"] or report["suspicious"] or any(
                info["mismatched"] or info["orphans"] for info in report["languages"].values())
            sys.exit(2 if problems else 0)
        result = engine.ignore(args.loc_ignore_file, args.loc_ignore_keys)
    except (ProfileError, ValueError) as e:
        func.error(str(e))
        sys.exit(1)
    if result["dropped"]:
        func.out(f"Dropped from {args.loc_ignore_file}: {', '.join(result['dropped'])} (never proposed again)")
    if result["unknown"]:
        func.out(f"Not in its extraction: {', '.join(result['unknown'])}")
    sys.exit(0 if result["dropped"] else 1)


def render_summary(summary) -> str:
    lines = [f"Localization: {summary['files']} source files, {summary['keys']} keys in "
             f"{summary['catalogs']} catalogs ({summary['source_lang']})"]
    for step, counts in summary["steps"].items():
        parts = ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))
        lines.append(f"  {step:<9} {parts}")
    for lang, info in summary["languages"].items():
        lines.append(f"  {lang:<9} {info['translated']} translated, {info['missing']} missing")
    return "\n".join(lines)


def render_check(report) -> str:
    lines = [f"Check: {report['keys']} keys"]

    def section(title, items, fmt, limit=40):
        if not items:
            return
        lines.append(f"\n{title} ({len(items)}):")
        lines.extend("  " + fmt(item) for item in items[:limit])
        if len(items) > limit:
            lines.append(f"  ... +{len(items) - limit} more")

    section("Failed files", report["failed"], lambda i: f"{i['file']}: {i['error']}")
    section("Suspicious (ai localize ignore FILE KEY to drop)", report["suspicious"],
            lambda i: f"{i['key']}: {i['reason']}: {i['text']!r}")
    section("Rejected while extracting", report["rejected"], lambda i: f"{i['file']} @[{i['key']}]: {i['reason']}")
    for lang, info in report["languages"].items():
        lines.append(f"\n{lang}: {info['missing']} missing")
        section(f"{lang}: translations to fix", info["mismatched"], lambda i: f"{i['key']}: {i['reason']}")
        section(f"{lang}: keys with no source", info["orphans"], str)
    if len(lines) == 1:
        lines.append("Nothing to review.")
    return "\n".join(lines)


def render_result(event) -> str:
    from ai.agents.chat_ui import renderer as R
    where = f"{R.GREY}[{event['index']}/{event['total']}]{R.RESET}"
    status = event.get("status")
    head = f"{where} {event['step']:<9} {event['file']}"
    if status == "error":
        return f"{R.RED}{R.BULLET}{R.RESET} {head}\n  {R.GREY}{R.ELBOW}  {R.RED}{event.get('error')}{R.RESET}"
    if event["step"] == "extract":
        detail = {"adopted": "localized by hand, kept", "empty": "no user-facing strings"}.get(
            status, f"{event.get('keys', 0)} strings, {event.get('added', 0)} new")
        rejected = event.get("rejected") or []
        if rejected:
            detail += f", {len(rejected)} rejected"
    elif event["step"] == "inject":
        detail = (f"{event.get('applied', 0)} lookups ({event.get('deterministic', 0)} direct, "
                  f"{event.get('model', 0)} via model)")
        if event.get("missing"):
            detail += f", {len(event['missing'])} not placed"
    else:
        detail = f"{event.get('translated', 0)}/{event.get('keys', 0)} translated"
        if event.get("rejected"):
            detail += f", {len(event['rejected'])} rejected"
    line = f"{R.GREEN}{R.BULLET}{R.RESET} {head} {R.GREY}{detail} · {event.get('seconds', 0)}s{R.RESET}"
    for item in (event.get("rejected") or [])[:8]:
        line += f"\n  {R.GREY}{R.ELBOW}  {item.get('key')}: {item.get('reason')}{R.RESET}"
    for problem in (event.get("problems") or [])[:5]:
        line += f"\n  {R.GREY}{R.ELBOW}  {problem}{R.RESET}"
    return line


def run_command(prog, args, directory_manager) -> None:
    import sys
    import ai.functions as func
    from ai.modules.localize.profile import ProfileError
    from ai.services.process_manager import ProcessManager
    action = getattr(args, "localize_action", None)
    if action not in MODEL_ACTIONS:
        return
    if not prog.llm:
        func.error("No model loaded.")
        sys.exit(1)
    show_diff = getattr(args, "loc_show_diff", False) or getattr(args, "loc_dry_run", False)

    def progress(event):
        if event["event"] == "start":
            ProcessManager.set_state("activity", f"[{event['index']}/{event['total']}] {event['step']} {event['file']}")
            return
        func.out(render_result(event))
        if show_diff and event.get("diff"):
            func.out(event["diff"])

    try:
        engine = _engine(prog.llm, progress)
    except ProfileError as e:
        func.error(str(e))
        sys.exit(1)
    files = [f.strip() for f in (args.loc_files or "").split(",") if f.strip()] or None
    languages = [x.strip() for x in (args.loc_to or "").split(",") if x.strip()] or None
    try:
        report = engine.run(action, mode=args.loc_mode, files=files, max_files=args.loc_max or None,
                            force=args.loc_force, dry_run=args.loc_dry_run, languages=languages,
                            reset=getattr(args, "loc_reset", False))
    except ValueError as e:
        func.error(str(e))
        sys.exit(2)
    if report.get("pruned"):
        func.out(f"Forgotten (no longer in the profile): {', '.join(report['pruned'])}")
    results = report["results"]
    failed = [r for r in results if r.get("status") == "error"]
    if not results:
        func.out("Nothing to do.")
    else:
        func.out(f"\n{action}: {len(results) - len(failed)} ok, {len(failed)} failed in {report['seconds']}s"
                 + (" (dry run: nothing written)" if args.loc_dry_run else ""))
    sys.exit(0 if not failed else 2)


MAINTENANCE = (status_command,)
AFTER_MODEL = (run_command,)
