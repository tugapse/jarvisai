"""``ai models``: list model configs and write new ones."""
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.entities.model_enums import ModelType

NAME = "models"
HELP = "List the model configs or generate a new one"
DESCRIPTION = """Model configs live in user/models/ (yours, win) and system/models/ (shipped).

  ai models list                       what's available
  ai models generate NAME --type gguf  write a starting config to user/models/
  ai -md agents/lite -m "hi"           use one for a run

On the JARVIS server running on this machine (ai server / ai service):
  ai models status                     what it has loaded and what it is doing
  ai models load agents/lite           load a config now (swaps out the loaded one)
  ai models unload                     free the GPU/RAM
"""

DEFAULTS = {"list_models": False, "generate_config": None, "model_type": None, "force": False,
            "load_model": None, "unload_model": False, "model_status": False,
            "server_target": None, "on_busy": "wait"}

LEGACY = {
    "--list-models": "ai models list", "-l": "ai models list",
    "--generate-config": "ai models generate", "--model-type": "ai models generate NAME --type",
}

_TYPES = [t.value for t in ModelType]


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "models_command")
    add_command(actions, "list", "List the available model configs", usage="%(prog)s").set_defaults(list_models=True)

    generate = add_command(actions, "generate", "Write a new model config to user/models/",
                           usage="%(prog)s NAME --type TYPE")
    generate.add_argument("generate_config", metavar="NAME", help="File name (.json optional)")
    generate.add_argument("--type", dest="model_type", choices=_TYPES, required=True, help="Provider type")
    generate.add_argument("--force", action="store_true", help="Replace the config if it already exists")

    status = add_command(actions, "status", "Show what the local JARVIS server has loaded",
                         usage="%(prog)s [--server PORT]")
    status.set_defaults(model_status=True)
    _add_server_option(status)

    load = add_command(actions, "load", "Load a model config on the local JARVIS server",
                       usage="%(prog)s NAME [--force | --no-wait] [--server PORT]")
    load.add_argument("load_model", metavar="NAME", help="Model config (as in 'ai models list')")
    busy = load.add_mutually_exclusive_group()
    busy.add_argument("--force", dest="on_busy", action="store_const", const="force",
                      help="Cancel what the loaded model is doing (a chat or an agent run) and swap now")
    busy.add_argument("--no-wait", dest="on_busy", action="store_const", const="fail",
                      help="Give up if the loaded model is in use (default: wait until it is free)")
    _add_server_option(load)

    unload = add_command(actions, "unload", "Unload the model from the local JARVIS server",
                         usage="%(prog)s [--server PORT]")
    unload.set_defaults(unload_model=True)
    _add_server_option(unload)


def _add_server_option(parser):
    parser.add_argument("--server", dest="server_target", metavar="PORT|URL",
                        help="Which server, when several are running (port or endpoint)")


def add_legacy(parser):
    parser.add_argument("--list-models", "-l", action="store_true", help=SUPPRESS)
    parser.add_argument("--generate-config", metavar="FILENAME", type=str, help=SUPPRESS)
    parser.add_argument("--model-type", type=str, choices=_TYPES, help=SUPPRESS)


def list_models(out=None) -> int:
    """
    Prints every model config: user/models/ first (they win), then system/models/.
    A system config hidden by a user one with the same name is marked. Returns how many were listed.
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
                    detail = f"{Color.RED}unreadable: {e}{Color.RESET}"
                hidden = f"  {Color.DIM}(hidden by user/models){Color.RESET}" if key in seen else ""
                rows.append((key, detail, hidden))
                seen.add(key)
        out(f"{Color.CYAN}{label}/models{Color.RESET}  {Color.DIM}{folder}{Color.RESET}")
        if not rows:
            out("  (none)")
        width = max((len(k) for k, _, _ in rows), default=0)
        for key, detail, hidden in sorted(rows):
            out(f"  {key.ljust(width)}  {detail}{hidden}")
            count += 1
    out("\nUse one with: ai -md NAME ...   (default: MODEL_CONFIG_NAME in config.json)")
    return count


# --- handlers -----------------------------------------------------------------------

def generate_config(prog, args, directory_manager) -> None:
    """
    Generates a default model configuration file based on user input.

    :param prog: The main program instance.
    :param args: The parsed arguments containing configuration generation flags.
    :param parser: The argument parser instance, used for error reporting.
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
        func.error("Generating a model config needs a type: ai models generate NAME --type TYPE")
        sys.exit(2)

    try:
        model_type_enum = ModelType(args.model_type)
        config_filename = args.generate_config if args.generate_config.endswith(".json") else f"{args.generate_config}.json"

        models_dir = directory_manager.get_user_models_directory()
        func.ensure_directory_exists(models_dir)

        full_filepath = os.path.join(models_dir, config_filename)
        if os.path.exists(full_filepath) and not getattr(args, "force", False):
            func.error(f"Model config already exists: {full_filepath} (use --force to replace it)")
            sys.exit(1)
        model_name = config_filename[:-len(".json")]
        new_config = ModelConfigManager.generate_default_config(model_name=model_name, model_type=model_type_enum)

        ModelConfigManager.save_config(new_config, full_filepath) 
        print(format_text(f"\nConfiguration saved to: {full_filepath}", Color.GREEN))
    except Exception as e:
        func.error(f"Config generation failed: {e}")
        sys.exit(1)
    sys.exit(0)


def list_command(prog, args, directory_manager) -> None:
    """
    Lists the available model configs (user/models/ then system/models/).

    :param args: The parsed arguments containing the --list-models flag.
    :raises SystemExit: Exits after displaying the status message.
    """
    import sys
    if args.list_models:
        from ai.cli.models import list_models
        list_models()
        sys.exit(0)


def _print_status(control, out) -> None:
    from ai.color import Color
    health = control.status()
    loaded = health.get("model") if health.get("loaded") else None
    out(f"{Color.CYAN}JARVIS server{Color.RESET}  {control.endpoint}  {Color.DIM}pid {control.server.get('pid', '?')}{Color.RESET}")
    if health.get("relay"):
        out(f"  relay to  {health['relay']}")
    out(f"  model     {Color.GREEN + loaded + Color.RESET if loaded else '(none loaded)'}")
    out(f"  activity  {health.get('activity') or '?'}")
    available = health.get("available") or []
    out(f"  can load  {len(available)} configs  {Color.DIM}(ai models list){Color.RESET}")


def server_command(prog, args, directory_manager) -> None:
    """``ai models status|load|unload``: talks to the JARVIS server running on this machine."""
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
            wait = " (waiting for the model in use to be free)" if args.on_busy == "wait" else ""
            func.out(f"Loading {args.load_model} on {control.endpoint}{wait}...")
            result = control.load(args.load_model, args.on_busy or "wait")
            previous = result.get("previous")
            swapped = f" (was {previous})" if previous and previous != result.get("model") else ""
            func.out(f"{Color.GREEN}{result.get('model')} is loaded{Color.RESET}{swapped}.")
        else:
            result = control.unload()
            if result.get("model"):
                func.out(f"{Color.GREEN}Unloaded {result['model']}{Color.RESET} from {control.endpoint}.")
            else:
                func.out(f"No model was loaded on {control.endpoint}.")
    except ServerControlError as e:
        func.error(str(e))
        sys.exit(1)
    sys.exit(0)


MAINTENANCE = (generate_config, list_command, server_command)
