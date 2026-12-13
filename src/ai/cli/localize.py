"""ai localize: extract the user-facing strings of a project, translate them, and put lookups in the code."""
import argparse

from ai.cli.base import add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string using a given key from the LocaleService.

    :param key: The translation key to look up.
    :param kwargs: Keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.localize.{key}", **kwargs)


NAME = "localize"
HELP = _t("help.localize")
DESCRIPTION = (_t("help.localization_steps") + "\n")

DEFAULTS = {
    "localize_action": None, "localize_status": False, "loc_ignore_file": None, "loc_ignore_keys": [], "loc_revert_file": None, "loc_revert_keys": [], "loc_files": None, "loc_max": 0, "loc_mode": "changed",
    "loc_force": False, "loc_reset": False, "loc_dry_run": False, "loc_to": None, "loc_show_diff": False,
    "loc_out": None, "loc_single": False, "loc_nested": False, "loc_fallback": False,
}

LEGACY = {}

MODEL_ACTIONS = ("extract", "inject", "translate")


def register(subparsers, parent):
    """
    Registers the 'localize' command and its subcommands with the argument parser.

    :param subparsers: The subparsers object to add the command to.
    :param parent: The parent parser object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION [OPTIONS]")
    actions = add_actions(parser, "localize_action")

    status = add_command(actions, "status", _t("help.status_command"), usage="%(prog)s")
    status.set_defaults(localize_status=True)   # runs without loading a model (main.py maintenance keys)

    check = add_command(actions, "check", _t("help.check_command"),
                        usage="%(prog)s")
    check.set_defaults(localize_status=True)

    ignore = add_command(actions, "ignore", _t("help.ignore_command"),
                         usage="%(prog)s FILE KEY...")
    ignore.add_argument("loc_ignore_file", metavar="FILE", help=_t("help.ignore_file_description"))
    ignore.add_argument("loc_ignore_keys", nargs="+", metavar="KEY")
    ignore.set_defaults(localize_status=True)

    revert = add_command(actions, "revert", _t("help.revert_command_description"),
                         usage="%(prog)s FILE KEY...")
    revert.add_argument("loc_revert_file", metavar="FILE", help=_t("help.ignore_file_description"))
    revert.add_argument("loc_revert_keys", nargs="+", metavar="KEY")
    revert.set_defaults(localize_status=True)

    export = add_command(actions, "export", _t("help.export_command"), usage="%(prog)s [OPTIONS]")
    export.add_argument("--out", dest="loc_out", metavar="PATH", help=_t("help.export_out_description"))
    export.add_argument("--to", dest="loc_to", metavar="LANGS", help=_t("help.export_languages_description"))
    export.add_argument("--single", dest="loc_single", action="store_true", help=_t("help.export_single_description"))
    export.add_argument("--nested", dest="loc_nested", action="store_true", help=_t("help.export_nested_description"))
    export.add_argument("--fallback", dest="loc_fallback", action="store_true",
                        help=_t("help.export_fallback_description"))
    export.set_defaults(localize_status=True)

    def common(command, files_help=_t("help.files_help_2")):
        """
        Adds common arguments (--model, --local, --files, --max) to a command.

        :param command: The argparse command object to modify.
        :param files_help: Help string for the --files argument.
        """
        command.add_argument("--model", "-md", type=str, help=_t("help.model_config_description"))
        command.add_argument("--local", action="store_true",
                             help=_t("help.load_model_description"))
        command.add_argument("--files", dest="loc_files", metavar="FILES", help=files_help)
        command.add_argument("--max", dest="loc_max", type=int, metavar="N", help=_t("help.max_files_description"))

    extract = add_command(actions, "extract", _t("help.extract_command"),
                          usage="%(prog)s [OPTIONS]")
    common(extract)
    extract.add_argument("--mode", dest="loc_mode", metavar="MODE", help=_t("help.extract_mode_description"))
    extract.add_argument("--force", dest="loc_force", action="store_true",
                         help=_t("help.extract_force_description"))
    extract.add_argument("--reset", dest="loc_reset", action="store_true",
                         help=_t("help.extract_reset_description"))

    inject = add_command(actions, "inject", _t("help.inject_command"),
                         usage="%(prog)s [OPTIONS]")
    common(inject)
    inject.add_argument("--mode", dest="loc_mode", metavar="MODE", help=_t("help.extract_mode_description"))
    inject.add_argument("--dry-run", dest="loc_dry_run", action="store_true", help=_t("help.inject_dry_run_description"))
    inject.add_argument("--diff", dest="loc_show_diff", action="store_true", help=_t("help.inject_diff_description"))

    translate = add_command(actions, "translate", _t("help.translate_command"),
                            usage="%(prog)s [--to LANGS] [OPTIONS]")
    common(translate, _t("help.translate_files_description"))
    translate.add_argument("--to", dest="loc_to", metavar="LANGS",
                           help=_t("help.translate_languages_description"))


def add_legacy(parser: argparse.ArgumentParser) -> None:
    """
    Adds legacy functionality to the parser.

    :param parser: The argparse.ArgumentParser instance.
    """
    pass


# --- handlers -----------------------------------------------------------------------

def _engine(llm=None, on_progress=None):
    """
    Initializes and returns the LocalizeEngine instance.

    :param llm: An optional LLM call object.
    :param on_progress: An optional progress callback function.
    :return: An instance of LocalizeEngine.
    """
    import os
    from ai.modules.localize.engine import LocalizeEngine
    from ai.modules.localize.profile import LocaleProfile
    llm_call = None
    if llm is not None:
        from ai.modules.knowledge.builder import default_llm_call
        llm_call = default_llm_call(llm)
    return LocalizeEngine(LocaleProfile.load(os.getcwd()), llm_call=llm_call, on_progress=on_progress)


def status_command(prog, args, directory_manager) -> None:
    """
    Handles commands that do not require an active LLM model (status, check, ignore, revert, export).

    :param prog: The program object.
    :param args: The parsed command-line arguments.
    :param directory_manager: The directory manager instance.
    :raises ProfileError: If there is an issue loading the localization profile.
    :raises ValueError: If an invalid argument is provided.
    :return: None. Exits the program with status code 0, 1, or 2.
    """
    import sys
    import ai.functions as func
    from ai.modules.localize.profile import ProfileError
    action = getattr(args, "localize_action", None)
    if action not in ("status", "ignore", "check", "revert", "export"):
        return
    try:
        engine = _engine()
        if action == "status":
            func.out(render_summary(engine.summary()))
            sys.exit(0)
        if action == "check":
            from ai.cli.localize_check import render_check
            report = engine.check()
            func.out(render_check(report))
            problems = report["failed"] or report["suspicious"] or any(
                info["mismatched"] or info["orphans"] for info in report["languages"].values())
            sys.exit(2 if problems else 0)
        if action == "export":
            languages = [x.strip() for x in (args.loc_to or "").split(",") if x.strip()] or None
            result = engine.export(args.loc_out, languages, single=args.loc_single, nested=args.loc_nested,
                                   fallback=args.loc_fallback)
            func.out(render_export(result))
            sys.exit(0)
        if action == "revert":
            result = engine.revert(args.loc_revert_file, args.loc_revert_keys)
            if result["reverted"]:
                func.out(_t("status.revert_success_message", loc_revert_file=args.loc_revert_file, result=', '.join(result['reverted'])))
            if result["unknown"]:
                func.out(_t("status.revert_unknown_message", result=', '.join(result['unknown'])))
            sys.exit(0 if result["reverted"] and not result["unknown"] else 1)
        result = engine.ignore(args.loc_ignore_file, args.loc_ignore_keys)
    except (ProfileError, ValueError) as e:
        func.error(str(e))
        sys.exit(1)
    if result["dropped"]:
        func.out(_t("status.dropped_message", loc_ignore_file=args.loc_ignore_file, result=', '.join(result['dropped'])))
    if result["unknown"]:
        func.out(_t("status.unknown_message", result=', '.join(result['unknown'])))
    sys.exit(0 if result["dropped"] else 1)


def render_summary(summary) -> str:
    """
    Renders a human-readable summary of the localization status.

    :param summary: A dictionary containing localization summary data.
    :return: A formatted string summary.
    """
    lines = [_t("status.summary_header", summary=summary['files'], summary1=summary['keys'], summary2=summary['catalogs'], summary3=summary['source_lang'])]
    for step, counts in summary["steps"].items():
        parts = ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))
        lines.append(f"  {step:<9} {parts}")
    for lang, info in summary["languages"].items():
        lines.append(("  " + _t("status.language_summary", lang=lang, info=info['translated'], info1=info['missing'])))
    return "\n".join(lines)


def render_export(result) -> str:
    """
    Renders the results of the localization export operation.

    :param result: A dictionary containing export results.
    :return: A formatted string detailing the export process.
    """
    lines = [_t("status.export_written", files=", ".join(result["files"]))]
    for lang, info in result["languages"].items():
        line = "  " + _t("status.export_language", lang=lang, keys=info["keys"])
        if info["missing"]:
            key = "status.export_missing_filled" if result["fallback"] else "status.export_missing_left_out"
            line += _t(key, count=info["missing"])
        if info["orphans"]:
            line += _t("status.export_orphans_left_out", count=info["orphans"])
        lines.append(line)
    return "\n".join(lines)


def render_result(event, step=None) -> str:
    """
    Renders the result of a single file processing event during localization.

    :param event: A dictionary containing the event details (e.g., file, status, keys).
    :param step: The progress_eta.Step object indicating the current phase (e.g., 'extract', 'inject').
    :return: A formatted string representing the event result.
    """
    from ai.services import progress_eta
    from ai.agents.chat_ui import renderer as R
    where = f"{R.GREY}[{event['index']}/{event['total']}]{R.RESET}"
    status = event.get("status")
    head = f"{where} {event['step']:<9} {event['file']}"
    if status == "error":
        return f"{R.RED}{R.BULLET}{R.RESET} {head}\n  {R.GREY}{R.ELBOW}  {R.RED}{event.get('error')}{R.RESET}"
    if event["step"] == "extract":
        detail = {"adopted": _t("status.localized_by_hand_kept"), "empty": _t("status.no_user_facing_strings")}.get(
            status, _t("status.strings_added_new", event=event.get('keys', 0), event1=event.get('added', 0)))
        rejected = event.get("rejected") or []
        if rejected:
            detail += _t("status.rejected_count", rejected=len(rejected))
    elif event["step"] == "inject":
        detail = (_t("status.lookups_applied", event=event.get('applied', 0), event1=event.get('deterministic', 0), event2=event.get('model', 0)))
        if event.get("missing"):
            detail += _t("status.not_placed_count", event=len(event['missing']))
    else:
        detail = _t("status.translated_count", event=event.get('translated', 0), event1=event.get('keys', 0))
        if event.get("rejected"):
            detail += _t("status.rejected_in_result", event=len(event['rejected']))
    times = progress_eta.render(step) if step else f"{event.get('seconds', 0)}s"
    line = f"{R.GREEN}{R.BULLET}{R.RESET} {head} {R.GREY}{detail} · {times}{R.RESET}"
    for item in (event.get("rejected") or [])[:8]:
        line += f"\n  {R.GREY}{R.ELBOW}  {item.get('key')}: {item.get('reason')}{R.RESET}"
    for problem in (event.get("problems") or [])[:5]:
        line += f"\n  {R.GREY}{R.ELBOW}  {problem}{R.RESET}"
    return line


def run_command(prog, args, directory_manager) -> None:
    """
    Executes the main localization workflow (extract, inject, translate) using an LLM.

    :param prog: The program object, expected to contain the loaded LLM.
    :param args: The parsed command-line arguments.
    :param directory_manager: The directory manager instance.
    :raises ProfileError: If the localization profile cannot be loaded.
    :raises ValueError: If an invalid operation parameter is provided.
    :return: None. Exits the program with status code 0, 1, or 2.
    """
    import sys
    import ai.functions as func
    from ai.modules.localize.profile import ProfileError
    from ai.services.process_manager import ProcessManager
    action = getattr(args, "localize_action", None)
    if action not in MODEL_ACTIONS:
        return
    if not prog.llm:
        func.error(_t("error.no_model_loaded"))
        sys.exit(1)
    show_diff = getattr(args, "loc_show_diff", False) or getattr(args, "loc_dry_run", False)

    from ai.services import progress_eta
    timing = {}

    def progress(event):
        """
        Callback function used by the engine to update progress in the CLI.

        :param event: The progress event dictionary.
        """
        activity = f"[{event['index']}/{event['total']}] {event['step']} {event['file']}"
        if event["event"] == "start":
            run = timing.get("run")
            if run is None or run.total != event["total"]:      # translate runs one queue per language
                timing["run"] = progress_eta.Progress(event["total"])
                timing.pop("step", None)
            left = progress_eta.render_left(timing.get("step"))
            ProcessManager.set_state("activity", f"{activity} · {left}" if left else activity)
            return
        timing["step"] = timing["run"].finish(event.get("seconds", 0)) if "run" in timing else None
        func.out(render_result(event, timing["step"]))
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
        func.out(_t("help.files_help", report=', '.join(report['pruned'])))
    results = report["results"]
    failed = [r for r in results if r.get("status") == "error"]
    if not results:
        func.out(_t("status.nothing_to_do"))
    else:
        func.out(("\n" + _t("status.command_summary", action=action, results=len(results) - len(failed), failed=len(failed), report=report['seconds'], args=(" " + _t("status.dry_run_note")) if args.loc_dry_run else "")))
    sys.exit(0 if not failed else 2)


MAINTENANCE = (status_command,)
AFTER_MODEL = (run_command,)