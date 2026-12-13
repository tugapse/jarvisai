"""ai models: list model configs and write new ones."""
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.entities.model_enums import ModelType
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key using the LocaleService.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to substitute into the translation string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.models.{key}", **kwargs)


NAME = "models"
HELP = _t("help.models_list")
DESCRIPTION = (_t("help.models_generate") + "\n")

DEFAULTS = {"list_models": False, "generate_config": None, "model_type": None, "force": False,
            "load_model": None, "unload_model": False, "unload_target": None, "model_status": False,
            "server_target": None, "on_busy": "wait"}

LEGACY = {
    "--list-models": "ai models list", "-l": "ai models list",
    "--generate-config": "ai models generate", "--model-type": "ai models generate NAME --type",
}

_TYPES = [t.value for t in ModelType]


def register(subparsers, parent):
    """
    Registers the 'models' command group with the main parser.

    :param subparsers: The subparsers object to register the command under.
    :param parent: The parent parser object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "models_command")
    add_command(actions, "list", _t("help.models_list_desc"), usage="%(prog)s").set_defaults(list_models=True)

    generate = add_command(actions, "generate", _t("help.models_generate_desc"),
                           usage="%(prog)s NAME --type TYPE")
    generate.add_argument("generate_config", metavar="NAME", help=_t("label.generate_config_name"))
    generate.add_argument("--type", dest="model_type", choices=_TYPES, required=True, help=_t("label.generate_config_type"))
    generate.add_argument("--force", action="store_true", help=_t("label.generate_config_force"))

    status = add_command(actions, "status", _t("help.models_status_desc"),
                         usage="%(prog)s [--server PORT]")
    status.set_defaults(model_status=True)
    _add_server_option(status)

    load = add_command(actions, "load", _t("help.models_load_desc"),
                       usage="%(prog)s NAME [--force | --no-wait] [--server PORT]")
    load.add_argument("load_model", metavar="NAME", help=_t("label.load_model_desc"))
    busy = load.add_mutually_exclusive_group()
    busy.add_argument("--force", dest="on_busy", action="store_const", const="force",
                      help=_t("label.load_force_desc"))
    busy.add_argument("--no-wait", dest="on_busy", action="store_const", const="fail",
                      help=_t("label.load_no_wait_desc"))
    _add_server_option(load)

    unload = add_command(actions, "unload", _t("help.models_unload_desc"),
                         usage="%(prog)s [NAME] [--server PORT]")
    unload.add_argument("unload_target", metavar="NAME", nargs="?", default=None,
                        help=_t("label.unload_model_desc"))
    unload.set_defaults(unload_model=True)
    _add_server_option(unload)


def _add_server_option(parser):
    """
    Adds the --server option to a given parser, allowing connection to a specific server instance.

    :param parser: The parser object to modify.
    """
    parser.add_argument("--server", dest="server_target", metavar="PORT|URL",
                        help=_t("help.server_option_desc"))


def add_legacy(parser):
    """
    Adds legacy command-line arguments to the parser for backward compatibility.

    :param parser: The parser object to add legacy arguments to.
    """
    parser.add_argument("--list-models", "-l", action="store_true", help=SUPPRESS)
    parser.add_argument("--generate-config", metavar="FILENAME", type=str, help=SUPPRESS)
    parser.add_argument("--model-type", type=str, choices=_TYPES, help=SUPPRESS)


def list_models(out=None) -> int:
    """
    Prints every model config: user/models/ first (they win), then system/models/.
    A system config hidden by a user one with the same name is marked. Returns how many were listed.

    :param out: A callable function used to print output (defaults to func.out).
    :return: The total count of models listed.
    """
    import json
    import os

    import ai.functions as func
    from ai.color import Color
    from ai.services.model_orchestrator import ModelOrchestrator

    out = out or func.out
    folders = ModelOrchestrator.config_folders()          # [user, system]
    labels = ["user", "system"]
    seen = set()
    count = 0
    for label, folder in zip(labels, folders):
        rows = []
        for root, _dirs, files in os.walk(folder):
            for name in sorted(files):
                if not name.endswith(".json"):
                    continue
                path = os.path.join(root, name)
                key = os.path.relpath(path, folder)[:-5].replace(os.sep, "/")
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    detail = f"{data.get('model_type', '?')}  {data.get('model_name', '')}"
                except Exception as e:
                    detail = _t("error.config_unreadable", RED=Color.RED, e=e, RESET=Color.RESET)
                hidden = ("  " + _t("warn.config_hidden", DIM=Color.DIM, RESET=Color.RESET)) if key in seen else ""
                rows.append((key, detail, hidden))
                seen.add(key)
        out(f"{Color.CYAN}{label}/models{Color.RESET}  {Color.DIM}{folder}{Color.RESET}")
        if not rows:
            out("  (none)")
        width = max((len(k) for k, _, _ in rows), default=0)
        for key, detail, hidden in sorted(rows):
            out(f"  {key.ljust(width)}  {detail}{hidden}")
            count += 1
    out(("\n" + _t("status.list_usage_prompt")))
    return count


# --- handlers -----------------------------------------------------------------------

def generate_config(prog, args, directory_manager) -> None:
    """
    Generates a default model configuration file based on user input.

    :param prog: The main program instance.
    :param args: The parsed arguments containing configuration generation flags.
    :param directory_manager: The directory management service.
    :raises SystemExit: Exits after successfully generating the config or upon failure.
    """
    import os
    import sys
    import ai.functions as func
    from ai.color import Color, format_text
    from ai.model_config_manager import ModelConfigManager
    from ai.entities.model_enums import ModelType
    if not args.generate_config:
        return

    if not args.model_type:
        func.error(_t("error.generate_missing_type"))
        sys.exit(2)

    try:
        model_type_enum = ModelType(args.model_type)
        config_filename = args.generate_config if args.generate_config.endswith(".json") else f"{args.generate_config}.json"

        models_dir = directory_manager.get_user_models_directory()
        func.ensure_directory_exists(models_dir)

        full_filepath = os.path.join(models_dir, config_filename)
        if os.path.exists(full_filepath) and not getattr(args, "force", False):
            func.error(_t("error.config_exists", full_filepath=full_filepath))
            sys.exit(1)
        model_name = config_filename[:-len(".json")]
        new_config = ModelConfigManager.generate_default_config(model_name=model_name, model_type=model_type_enum)

        ModelConfigManager.save_config(new_config, full_filepath) 
        print(format_text(("\n" + _t("status.config_saved", full_filepath=full_filepath)), Color.GREEN))
    except Exception as e:
        func.error(_t("error.config_generation_failed", e=e))
        sys.exit(1)
    sys.exit(0)


def list_command(prog, args, directory_manager) -> None:
    """
    Lists the available model configs (user/models/ then system/models/).

    :param prog: The main program instance.
    :param args: The parsed arguments containing the --list-models flag.
    :param directory_manager: The directory management service.
    :raises SystemExit: Exits after displaying the status message.
    """
    import sys
    if args.list_models:
        from ai.cli.models import list_models
        list_models()
        sys.exit(0)


def _print_status(control, out) -> None:
    """
    Prints the current status of the JARVIS server connection.

    :param control: The ServerControl instance providing server status.
    :param out: The output stream callable.
    """
    from ai.color import Color
    health = control.status()
    loaded = health.get("model") if health.get("loaded") else None
    # Servers before API level 12 keep one model and send no "models" list.
    models = health.get("models") if isinstance(health.get("models"), list) else ([loaded] if loaded else [])
    out(_t("status.jarvis_server_info", CYAN=Color.CYAN, RESET=Color.RESET, endpoint=control.endpoint, DIM=Color.DIM, control=control.server.get('pid', '?')))
    if health.get("relay"):
        out(("  " + _t("status.jarvis_relay", health=health['relay'])))
    names = ", ".join(Color.GREEN + m + Color.RESET for m in models) if models else _t("status.no_models_loaded")
    limit = health.get("max_loaded_models")
    if isinstance(limit, int) and not isinstance(limit, bool):
        names += "  " + Color.DIM + (_t("status.models_limit", limit=limit) if limit else
                                     _t("status.models_no_limit")) + Color.RESET
    out(f"  models    {names}")
    out(f"  activity  {health.get('activity') or '?'}")
    available = health.get("available") or []
    out(("  " + _t("status.can_load_configs", available=len(available), DIM=Color.DIM, RESET=Color.RESET)))


def server_command(prog, args, directory_manager) -> None:
    """
    Handles server-related commands: status, load, or unload. This interacts with the JARVIS server.

    :param prog: The main program instance.
    :param args: The parsed arguments containing server interaction flags.
    :param directory_manager: The directory management service.
    :raises SystemExit: Exits after executing the server command or upon failure.
    """
    if not (args.model_status or args.load_model or args.unload_model):
        return
    import sys
    import ai.functions as func
    from ai.color import Color
    from ai.services.server_control import ServerControl, ServerControlError

    try:
        control = ServerControl.find(args.server_target)
        if args.model_status:
            _print_status(control, func.out)
        elif args.load_model:
            wait = (" " + _t("status.load_waiting_message")) if args.on_busy == "wait" else ""
            func.out(_t("status.loading_model_prompt", load_model=args.load_model, endpoint=control.endpoint, wait=wait))
            result = control.load(args.load_model, args.on_busy or "wait")
            previous = result.get("previous")
            if isinstance(result.get("evicted"), list):  # API level 12: other models may stay loaded
                evicted = result["evicted"]
                swapped = (" " + _t("status.model_evicted_message", evicted=", ".join(evicted))) if evicted else ""
            else:
                swapped = (" " + _t("status.model_swapped_message", previous=previous)) if previous and previous != result.get("model") else ""
            func.out(_t("status.model_loaded_message", GREEN=Color.GREEN, result=result.get('model'), RESET=Color.RESET, swapped=swapped))
        else:
            result = control.unload(args.unload_target)
            if result.get("model"):
                func.out(_t("status.model_unloaded_message", GREEN=Color.GREEN, result=result['model'], RESET=Color.RESET, endpoint=control.endpoint))
            else:
                func.out(_t("status.no_model_loaded_message", endpoint=control.endpoint))
    except ServerControlError as e:
        func.error(str(e))
        sys.exit(1)
    sys.exit(0)


MAINTENANCE = (generate_config, list_command, server_command)