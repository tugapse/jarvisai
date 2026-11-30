"""``ai service``: run the Brain Server in the background (systemd on Linux, Task Scheduler on Windows)."""
from ai.cli.base import SUPPRESS, JarvisHelpFormatter, add_actions, add_command

NAME = "service"
HELP = "Run the Brain Server as a background service: install, status, start/stop, disable, uninstall"
DESCRIPTION = """Keep the Brain Server running in the background, started with your session (or at boot).
It always starts in standby, with no model loaded: the first request that needs a model loads it,
and SERVER_IDLE_UNLOAD_MINUTES without use unloads it again.

  ai service install               install it, turn on autostart and start it now
  ai service install --boot        start at boot, before anyone logs in
  ai service install --print       only show the unit / task it would install
  ai service status                installed? running? and is the server answering?
  ai service start | stop | restart
  ai service disable               stop it and turn autostart off (kept installed)
  ai service enable                turn autostart back on and start it
  ai service logs [-f] [-n 200]    its output (journal on Linux, service.log on Windows)
  ai service uninstall             stop it and remove it

Linux: a systemd user service (~/.config/systemd/user/jarvis.service). Windows: a Task Scheduler
task (JARVIS) that runs as you. Host, port and relay come from config.json: after changing them,
run 'ai service restart'. API keys go in <AI>/user/config/service.env (KEY=VALUE lines).
"""

DEFAULTS = {"service_action": None, "service_boot": False, "service_no_start": False, "service_force": False,
            "service_print": False, "service_follow": False, "service_lines": 100,
            "service_run": False, "service_root": None}

LEGACY = {}

ACTIONS = (
    ("status", "Is it installed and running, and is the server answering"),
    ("start", "Start it now"),
    ("stop", "Stop it now (autostart stays as it is)"),
    ("restart", "Restart it (e.g. after changing config.json)"),
    ("enable", "Turn autostart on and start it"),
    ("disable", "Stop it and turn autostart off (stays installed)"),
    ("uninstall", "Stop it and remove it"),
)


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "service_command")

    install = add_command(actions, "install", "Install it, turn on autostart and start it",
                          usage="%(prog)s [--boot] [--no-start] [--force] [--print]")
    install.add_argument("--boot", dest="service_boot", action="store_true",
                         help="Start at boot instead of at login (Linux: lingering; Windows: needs admin)")
    install.add_argument("--no-start", dest="service_no_start", action="store_true",
                         help="Install and turn on autostart, but don't start it now")
    install.add_argument("--force", dest="service_force", action="store_true",
                         help="Reinstall over an existing service (e.g. after moving JARVIS or the AI folder)")
    install.add_argument("--print", dest="service_print", action="store_true",
                         help="Print the unit / task definition and change nothing")
    install.set_defaults(service_action="install")

    for action, text in ACTIONS:
        add_command(actions, action, text, usage="%(prog)s").set_defaults(service_action=action)

    logs = add_command(actions, "logs", "Show its output", usage="%(prog)s [-f] [-n LINES]")
    logs.add_argument("-f", "--follow", dest="service_follow", action="store_true", help="Keep following")
    logs.add_argument("-n", "--lines", dest="service_lines", type=int, metavar="LINES",
                      help="How many lines to show (default 100)")
    logs.set_defaults(service_action="logs")

    # What the service definition starts; not for typing by hand (hidden from the help).
    run = actions.add_parser("run", usage="%(prog)s [--root DIR]", formatter_class=JarvisHelpFormatter,
                             argument_default=SUPPRESS)
    run.add_argument("--root", dest="service_root", metavar="DIR", help="AI folder (AI_ASSISTANT_DIRECTORY)")
    run.set_defaults(service_run=True, server=True)


def add_legacy(parser):
    pass


# --- helpers ------------------------------------------------------------------------

def server_endpoint(root: str):
    """``(url, port)`` a client on this machine uses to reach the configured Brain Server."""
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


def probe(url: str, timeout: float = 2.0):
    """The server's ``/api/health`` answer, or None when nothing answers."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        return None


def describe_health(health) -> str:
    if not health:
        return "not answering"
    if health.get("relay"):
        return f"online, relay -> {health['relay']}"
    if health.get("loaded"):
        return f"online, model {health.get('model')} loaded"
    return "online, standby (no model loaded)"


def server_engine_missing() -> bool:
    import importlib.util
    return any(importlib.util.find_spec(name) is None for name in ("fastapi", "uvicorn"))


# --- handlers -----------------------------------------------------------------------

def service_command(prog, args, directory_manager) -> None:
    """``ai service <action>``: manages the service definition and exits."""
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
            func.error(f"Can't manage the service here: {reason}")
            func.out("Without a service manager, scripts/server/jarvis.sh keeps the server running (see guide/07).")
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
            func.error("The service isn't installed. Run: ai service install")
            sys.exit(1)

        if action == "uninstall":
            backend.uninstall()
            func.out(f"Service removed ({status.definition}).")
        elif action in ("start", "restart", "enable") and not status.active and probe(url):
            func.error(f"Something already answers on port {port} (another 'ai server'?). Stop it first.")
            sys.exit(1)
        else:
            getattr(backend, action)()
            func.out({
                "start": f"Service started. The server comes up at {url} in a few seconds (ai service status).",
                "stop": "Service stopped.",
                "restart": f"Service restarted ({url}).",
                "enable": "Autostart on; service started.",
                "disable": "Service stopped and autostart turned off (still installed: ai service enable).",
            }[action])
        sys.exit(0)
    except ServiceError as e:
        func.error(str(e))
        sys.exit(1)


def _install(func, Color, backend, status, args, root, url, port, missing_env_vars, service_launch, runner):
    import os
    import sys
    if status.installed and not args.service_force:
        func.error(f"The service is already installed ({status.definition}). "
                   "Use --force to reinstall, or: ai service uninstall")
        sys.exit(1)
    if server_engine_missing():
        func.out(f"{Color.YELLOW}[ ! ] The server engine (fastapi, uvicorn) isn't installed: "
                 f"run 'ai install' and pick the Neural Hub, or the service will fail to start.{Color.RESET}")
    if status.installed and status.active:
        backend.stop()

    launch = service_launch()
    where = backend.install(launch, boot=args.service_boot)
    func.out(f"{Color.GREEN}[ OK ] Installed the JARVIS {backend.kind}:{Color.RESET} {where}")
    func.out(f"       runs: {' '.join(launch.command)}")
    func.out(f"       autostart: {'at boot' if args.service_boot else 'at login'}")

    if args.service_no_start:
        func.out("       not started (--no-start): ai service start")
    elif probe(url):
        func.out(f"{Color.YELLOW}[ ! ] Something already answers on port {port} (another 'ai server'?), "
                 f"so the service wasn't started. Stop it, then: ai service start{Color.RESET}")
    else:
        backend.start()
        func.out(f"       started; the server comes up at {url} in a few seconds (ai service status)")

    env_path = runner.env_file(root)
    missing = [key for key in missing_env_vars() if key not in runner.read_env_file(env_path)]
    if missing:
        func.out(f"{Color.YELLOW}[ ! ] Set in this shell but not seen by the service: {', '.join(missing)}.{Color.RESET}")
        func.out(f"       Add them to {env_path} (KEY=VALUE lines), then: ai service restart")
    for note in backend.notes(launch, args.service_boot):
        func.out(f"       {note}")


def _print_status(func, Color, backend, status, url):
    if not status.installed:
        func.out(f"JARVIS service: {Color.DIM}not installed{Color.RESET} (ai service install)")
        health = probe(url)
        if health:
            func.out(f"  a server (not the service) answers at {url}: {describe_health(health)}")
        return
    color = Color.GREEN if status.active else Color.YELLOW
    func.out(f"JARVIS service ({backend.kind}): {color}{'running' if status.active else 'stopped'}{Color.RESET}")
    rows = [("state", status.state), ("autostart", "on" if status.enabled else "off")]
    if status.pid:
        rows.append(("pid", str(status.pid)))
    if status.since:
        rows.append(("since", status.since))
    rows.append(("definition", status.definition or "?"))
    rows.extend(status.details)
    health = probe(url)
    other = " (not this service: another 'ai server'?)" if health and not status.active else ""
    rows.append(("server", f"{url}: {describe_health(health)}{other}"))
    for label, value in rows:
        func.out(f"  {label:<12} {value}")


MAINTENANCE = (service_command,)
