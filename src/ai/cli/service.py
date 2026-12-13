"""ai service: run the Brain Server in the background (systemd on Linux, Task Scheduler on Windows)."""
from ai.cli.base import SUPPRESS, JarvisHelpFormatter, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key into a string, applying provided keyword arguments.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to format the translated string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.service.{key}", **kwargs)


NAME = "service"
HELP = _t("help.service_run")
DESCRIPTION = (_t("help.service_description") + "\n")

DEFAULTS = {"service_action": None, "service_boot": False, "service_no_start": False, "service_force": False,
            "service_print": False, "service_follow": False, "service_lines": 100,
            "service_run": False, "service_root": None}

LEGACY = {}

ACTIONS = (
    ("status", _t("action.status")),
    ("start", _t("action.start")),
    ("stop", _t("action.stop")),
    ("restart", _t("action.restart")),
    ("enable", _t("action.enable")),
    ("disable", _t("action.disable")),
    ("uninstall", _t("action.uninstall")),
)


def register(subparsers, parent):
    """
    Registers the 'service' command group with the main parser.

    :param subparsers: The subparsers object to register the command under.
    :param parent: The parent parser object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "service_command")

    install = add_command(actions, "install", _t("action.install"),
                          usage="%(prog)s [--boot] [--no-start] [--force] [--print]")
    install.add_argument("--boot", dest="service_boot", action="store_true",
                         help=_t("help.install_boot"))
    install.add_argument("--no-start", dest="service_no_start", action="store_true",
                         help=_t("help.install_no_start"))
    install.add_argument("--force", dest="service_force", action="store_true",
                         help=_t("help.install_force"))
    install.add_argument("--print", dest="service_print", action="store_true",
                         help=_t("help.install_print"))
    install.set_defaults(service_action="install")

    for action, text in ACTIONS:
        add_command(actions, action, text, usage="%(prog)s").set_defaults(service_action=action)

    logs = add_command(actions, "logs", _t("action.logs"), usage="%(prog)s [-f] [-n LINES]")
    logs.add_argument("-f", "--follow", dest="service_follow", action="store_true", help=_t("help.logs_follow"))
    logs.add_argument("-n", "--lines", dest="service_lines", type=int, metavar="LINES",
                      help=_t("help.logs_lines"))
    logs.set_defaults(service_action="logs")

    # What the service definition starts; not for typing by hand (hidden from the help).
    run = actions.add_parser("run", usage="%(prog)s [--root DIR]", formatter_class=JarvisHelpFormatter,
                             argument_default=SUPPRESS)
    run.add_argument("--root", dest="service_root", metavar="DIR", help=_t("help.run_root"))
    run.set_defaults(service_run=True, server=True)


def add_legacy(parser):
    """
    Adds legacy service commands to the parser.

    :param parser: The parser object to add legacy commands to.
    """
    pass


# --- helpers ------------------------------------------------------------------------

def server_endpoint(root: str) -> tuple[str, int]:
    """
    Determines the network endpoint (URL and port) where the Brain Server is expected to run.

    It reads configuration from config.json within the specified root directory.

    :param root: The root directory containing the service configuration.
    :return: A tuple containing the full URL string and the port number.
    """
    import json
    import os
    host, port = "0.0.0.0", 9999
    try:
        with open(os.path.join(root, "config.json"), encoding="utf-8") as f:
            settings = json.load(f)
        host = settings.get("SERVER_HOST") or host
        port = int(settings.get("SERVER_PORT") or port)
    except (OSError, ValueError, TypeError):
        pass
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    return f"http://{host}:{port}", port


def probe(url: str, timeout: float = 2.0) -> dict | None:
    """
    Attempts to connect to the server's health endpoint to check if the service is running.

    :param url: The base URL of the server.
    :param timeout: The maximum time to wait for a response in seconds.
    :return: A dictionary containing the health status if successful, or None if the connection fails.
    """
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        return None


def describe_health(health) -> str:
    """
    Translates the raw health dictionary from the server into a human-readable status string.

    :param health: The dictionary returned by the probe function.
    :return: A localized string describing the server's health state.
    """
    if not health:
        return _t("status.not_answering")
    if health.get("relay"):
        return _t("status.online_relay", health=health['relay'])
    if health.get("loaded"):
        return _t("status.online_loaded", health=health.get('model'))
    return _t("status.online_standby")


def server_engine_missing() -> bool:
    """
    Checks if the necessary Python libraries (fastapi or uvicorn) required for the server engine are installed.

    :return: True if required engines are missing, False otherwise.
    """
    import importlib.util
    return any(importlib.util.find_spec(name) is None for name in ("fastapi", "uvicorn"))


# --- handlers -----------------------------------------------------------------------

def service_command(prog, args, directory_manager) -> None:
    """
    Manages the lifecycle and status of the AI service.

    This function acts as the main entry point for service operations (install, start, stop, status, etc.).

    :param prog: The program name.
    :param args: The parsed command-line arguments.
    :param directory_manager: An object managing the service root directory.
    :raises ServiceError: If any service management operation fails.
    """
    action = getattr(args, "service_action", None)
    if not action:
        return
    import os
    import sys
    import ai.functions as func
    from ai.color import Color
    from ai.system_service import ServiceError, get_backend, runner
    from ai.system_service.launcher import missing_env_vars, service_launch

    root = directory_manager.get_root_dir()
    try:
        backend = get_backend(root=root)
        if action == "install" and getattr(args, "service_print", False):
            func.out(backend.render(service_launch(), boot=args.service_boot))
            sys.exit(0)
        reason = backend.available()
        if reason:
            func.error(_t("error.can_not_manage_service", reason=reason))
            func.out(_t("warn.no_service_manager"))
            sys.exit(1)

        if action == "logs":
            sys.exit(backend.logs(lines=args.service_lines, follow=args.service_follow))

        status = backend.status()
        url, port = server_endpoint(root)

        if action == "status":
            _print_status(func, Color, backend, status, url)
            sys.exit(0 if status.active else 3)

        if action == "install":
            _install(func, Color, backend, status, args, root, url, port, missing_env_vars, service_launch, runner)
            sys.exit(0)

        if not status.installed:
            func.error(_t("error.service_not_installed"))
            sys.exit(1)

        if action == "uninstall":
            backend.uninstall()
            func.out(_t("status.service_removed", definition=status.definition))
        elif action in ("start", "restart", "enable") and not status.active and probe(url):
            func.error(_t("error.something_already_answers", port=port))
            sys.exit(1)
        else:
            getattr(backend, action)()
            func.out({
                "start": _t("status.service_started", url=url),
                "stop": _t("status.service_stopped"),
                "restart": _t("status.service_restarted", url=url),
                "enable": _t("status.autostart_on"),
                "disable": _t("status.autostart_off"),
            }[action])
        sys.exit(0)
    except ServiceError as e:
        func.error(str(e))
        sys.exit(1)


def _install(func, Color, backend, status, args, root, url, port, missing_env_vars, service_launch, runner):
    """
    Handles the installation process for the AI service.

    :param func: The function used for outputting messages.
    :param Color: The color utility object.
    :param backend: The service backend instance.
    :param status: The current service status object.
    :param args: The parsed command-line arguments.
    :param root: The service root directory.
    :param url: The server endpoint URL.
    :param port: The server endpoint port.
    :param missing_env_vars: A function to retrieve missing environment variables.
    :param service_launch: A function to generate the service launch configuration.
    :param runner: The runner object for environment file handling.
    """
    import os
    import sys
    if status.installed and not args.service_force:
        func.error(_t("error.service_already_installed", definition=status.definition))
        sys.exit(1)
    if server_engine_missing():
        func.out(_t("warn.server_engine_missing", YELLOW=Color.YELLOW, RESET=Color.RESET))
    if status.installed and status.active:
        backend.stop()

    launch = service_launch()
    where = backend.install(launch, boot=args.service_boot)
    func.out(_t("status.service_installed", GREEN=Color.GREEN, kind=backend.kind, RESET=Color.RESET, where=where))
    func.out(("       " + _t("status.service_runs", launch=' '.join(launch.command))))
    func.out(("       " + _t("status.autostart_setting", args='at boot' if args.service_boot else 'at login')))

    if args.service_no_start:
        func.out(("       " + _t("warn.service_not_started")))
    elif probe(url):
        func.out(_t("warn.something_already_answers_install", YELLOW=Color.YELLOW, port=port, RESET=Color.RESET))
    else:
        backend.start()
        func.out(("       " + _t("status.server_comes_up", url=url)))

    env_path = runner.env_file(root)
    missing = [key for key in missing_env_vars() if key not in runner.read_env_file(env_path)]
    if missing:
        func.out(_t("warn.env_vars_missing", YELLOW=Color.YELLOW, missing=', '.join(missing), RESET=Color.RESET))
        func.out(("       " + _t("warn.env_vars_missing_prompt", env_path=env_path)))
    for note in backend.notes(launch, args.service_boot):
        func.out(f"       {note}")


def _print_status(func, Color, backend, status, url):
    """
    Prints a detailed, formatted status report of the AI service.

    :param func: The function used for outputting messages.
    :param Color: The color utility object.
    :param backend: The service backend instance.
    :param status: The current service status object.
    :param url: The server endpoint URL.
    """
    if not status.installed:
        func.out(_t("status.service_not_installed_prompt", DIM=Color.DIM, RESET=Color.RESET))
        health = probe(url)
        if health:
            func.out(("  " + _t("status.server_answers_prompt", url=url, health=describe_health(health))))
        return
    color = Color.GREEN if status.active else Color.YELLOW
    func.out(_t("status.service_state", kind=backend.kind, color=color, status='running' if status.active else 'stopped', RESET=Color.RESET))
    rows = [("state", status.state), ("autostart", "on" if status.enabled else "off")]
    if status.pid:
        rows.append(("pid", str(status.pid)))
    if status.since:
        rows.append(("since", status.since))
    rows.append(("definition", status.definition or "?"))
    rows.extend(status.details)
    health = probe(url)
    other = (" " + _t("status.another_server_prompt")) if health and not status.active else ""
    rows.append(("server", f"{url}: {describe_health(health)}{other}"))
    for label, value in rows:
        func.out(f"  {label:<12} {value}")


MAINTENANCE = (service_command,)