"""``ai server``: the Brain Server (models, agents and web UI over HTTP)."""
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.server.{key}", **kwargs)


NAME = "server"
HELP = "Run the Brain Server, relay mode, web UI versions, authenticator setup"
DESCRIPTION = (_t("help.description") + "\n")

DEFAULTS = {"server": False, "relay": None, "modules": [], "frontend": None, "server_totp_setup": False,
            "server_fallback": None, "server_fallback_command": False}

LEGACY = {
    "--server": "ai server",
    "--relay": "ai server --relay",
    "--modules": "ai server --modules",
    "--server-totp-setup": "ai server totp-setup",
    "--frontend": "ai server frontend",
}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s [--relay URL] [--modules ...]  |  %(prog)s ACTION")
    parser.add_argument("--relay", type=str, metavar="URL",
                        help=_t("help.relay_mode"))
    parser.add_argument("--modules", nargs="+", metavar="MODULE", help="Load specific server sub-modules")
    parser.set_defaults(server=True)

    actions = add_actions(parser, "server_command", required=False)
    totp = add_command(actions, "totp-setup", _t("help.totp_setup"),
                       usage="%(prog)s")
    totp.set_defaults(server=False, server_totp_setup=True)

    frontend = add_command(actions, "frontend", _t("help.frontend_versions"),
                           usage="%(prog)s list  |  %(prog)s use VERSION|bundled")
    frontend.add_argument("frontend", nargs="+", metavar="ACTION", help=_t("help.frontend_action"))
    frontend.set_defaults(server=False)

    fallback = add_command(actions, "fallback", _t("help.fallback_description"),
                           usage="%(prog)s [status | on [MODEL] | off | model MODEL]")
    fallback.add_argument("server_fallback", nargs="*", metavar="ACTION",
                          help=_t("help.fallback_action"))
    # A flag of its own: 'ai server fallback' alone parses to an empty (falsy) action list.
    fallback.set_defaults(server=False, server_fallback_command=True)


def add_legacy(parser):
    parser.add_argument("--server", action="store_true", help=SUPPRESS)
    parser.add_argument("--relay", type=str, metavar="URL", help=SUPPRESS)
    parser.add_argument("--modules", nargs="+", help=SUPPRESS)
    parser.add_argument("--server-totp-setup", action="store_true", help=SUPPRESS)
    parser.add_argument("--frontend", nargs="+", help=SUPPRESS)


# --- handlers -----------------------------------------------------------------------

def totp_setup(prog, args, directory_manager) -> None:
    """
    Creates (or replaces) the server's TOTP secret and prints it for an authenticator app.
    Run on the server machine: the secret never travels over the network.

    :param args: The parsed command-line arguments.
    :raises SystemExit: Always, after printing the secret.
    """
    import sys
    import ai.functions as func
    from ai.color import Color
    if not getattr(args, "server_totp_setup", False):
        return
    from ai.modules.server.services.auth import AuthService
    from ai.modules.server.services.totp import provisioning_uri

    guard = AuthService().totp
    if guard.enabled:
        answer = input((_t("error.totp_already_exists") + " "))
        if answer.strip().lower() not in ("y", "yes"):
            func.out("Kept the existing secret.")
            sys.exit(0)
    secret = guard.setup()
    func.out(_t("status.totp_enabled", GREEN=Color.GREEN, RESET=Color.RESET))
    func.out(("  " + _t("status.totp_secret", secret=secret)))
    func.out(("  " + _t("status.totp_uri", secret=provisioning_uri(secret))))
    try:
        import qrcode  # optional: shows a scannable code when installed
        qr = qrcode.QRCode(border=1)
        qr.add_data(provisioning_uri(secret))
        qr.print_ascii(invert=True)
    except ImportError:
        pass
    func.out(_t("status.totp_stored", path=guard.path))
    func.out(_t("warn.totp_config_required"))
    sys.exit(0)


def frontend(prog, args, directory_manager) -> None:
    """
    ``--frontend list``: the bundled, cached and active frontend versions.
    ``--frontend use <version>|bundled``: pins SERVER_FRONTEND_VERSION in config.json.

    :param args: The parsed command-line arguments.
    :raises SystemExit: Always, after the command.
    """
    import os
    import sys
    import ai.functions as func
    from ai.services.directory_manager import DirectoryManager
    command = getattr(args, "frontend", None)
    if not command:
        return
    import json as _json
    from ai.modules.server.services import frontend as fe

    config_path = os.path.join(DirectoryManager().get_root_dir(), "config.json")
    with open(config_path, encoding="utf-8") as f:
        settings = _json.load(f)
    pinned = settings.get("SERVER_FRONTEND_VERSION") or "bundled"

    if command[0] == "list":
        bundled = None
        if fe.BUNDLED_TAR.is_file():
            try:
                bundled = fe.archive_version(fe.BUNDLED_TAR).get("version")
            except Exception as e:
                func.out(_t("error.frontend_unreadable", e=e))
        func.out(_t("status.frontend_summary", bundled=bundled or 'none', pinned=pinned, API_LEVEL=fe.API_LEVEL))
        for entry in fe.cached_versions():
            marks = []
            if entry["version"] == bundled:
                marks.append("bundled")
            if entry["version"] == pinned:
                marks.append("pinned")
            level = entry["api_level"] if entry["api_level"] is not None else "?"
            func.out(f"  {entry['version']:<12} api_level {level:<3} {entry['built_at'] or ''}  {' '.join(marks)}")
        sys.exit(0)

    if command[0] == "use" and len(command) == 2:
        version = command[1]
        if version != "bundled":
            folder = fe.cache_root() / version
            if not (folder / "index.html").is_file():
                func.error(_t("error.frontend_not_in_cache", version=version))
                sys.exit(1)
            level = fe.read_version(folder).get("api_level") or 0
            if int(level) > fe.API_LEVEL:
                func.error(_t("error.frontend_api_level_mismatch", version=version, level=level, API_LEVEL=fe.API_LEVEL))
                sys.exit(1)
        if version == "bundled":
            settings.pop("SERVER_FRONTEND_VERSION", None)
        else:
            settings["SERVER_FRONTEND_VERSION"] = version
        with open(config_path, "w", encoding="utf-8") as f:
            _json.dump(settings, f, indent=4)
        func.out(_t("status.frontend_set_success", version=version))
        sys.exit(0)

    func.error(_t("error.frontend_usage"))
    sys.exit(1)


def _fallback_request(prog, method: str, body=None):
    """Asks the server running on this machine; None when no server answers there."""
    import httpx
    from ai.config import ProgramSetting
    from ai.services.locale_service import language_headers
    port = prog.config.get(ProgramSetting.SERVER_PORT, 9999)
    try:
        response = httpx.request(method, f"http://127.0.0.1:{port}/api/v1/brain/fallback", json=body,
                                 headers={"X-Jarvis-Client": "ai-cli", **language_headers()}, timeout=httpx.Timeout(30.0, connect=2.0))
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return None
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code == 404:
        return {"error": _t("error.fallback_server_too_old")}
    if response.status_code >= 400:
        return {"error": data.get("detail") or f"HTTP {response.status_code}"}
    return data


def _print_fallback(status: dict, live: bool) -> None:
    import ai.functions as func
    from ai.color import Color
    state = f"{Color.GREEN}on{Color.RESET}" if status.get("enabled") else "off"
    func.out(_t("status.fallback_state_model", state=state, status=status.get('model') or 'none', live="" if live else ("   " + _t("status.fallback_no_server_info"))))
    if live:
        func.out(("  " + _t("status.fallback_live_details", status=status.get('relay'), status1=status.get('loaded') or 'no', status2=status.get('calls', 0))))
        last = status.get("last")
        if last:
            func.out(("  " + _t("status.fallback_last_activity", last=last.get('at'), last1=last.get('model'), last2=last.get('reason'))))
    models = status.get("models")
    if models is not None:
        func.out(("  " + _t("status.fallback_local_models", models=', '.join(models) or 'none')))


def fallback(prog, args, directory_manager) -> None:
    """
    ``ai server fallback [status | on [MODEL] | off | model MODEL]``: the relay fallback. Applied
    live to the server running on this machine (it saves config.json); without one, config.json
    is written for the next start.

    :raises SystemExit: Always, after the command.
    """
    import sys
    import ai.functions as func
    if not getattr(args, "server_fallback_command", False):
        return
    command = getattr(args, "server_fallback", None) or []
    action = command[0] if command else "status"
    rest = command[1:]
    if action == "status" and not rest:
        body = None
    elif action == "on" and len(rest) <= 1:
        body = {"enabled": True, **({"model": rest[0]} if rest else {})}
    elif action == "off" and not rest:
        body = {"enabled": False}
    elif action == "model" and len(rest) == 1:
        body = {"model": rest[0]}
    else:
        func.error(_t("error.fallback_usage"))
        sys.exit(1)

    result = _fallback_request(prog, "GET" if body is None else "PUT", body)
    if result is not None and "error" not in result:
        _print_fallback(result, live=True)
        sys.exit(0)
    if result is not None and "relay mode" not in str(result.get("error")):
        func.error(str(result["error"]))
        sys.exit(1)

    # No relay server running here: the settings apply at the next ``ai server --relay``.
    from ai.modules.server.relay_fallback import FallbackError, RelayFallback
    offline = RelayFallback(prog.config, "-")
    if body is not None:
        try:
            offline.configure(body.get("enabled"), body.get("model"))
        except FallbackError as e:
            func.error(str(e))
            sys.exit(1)
    status = offline.status()
    status.pop("relay", None)
    _print_fallback(status, live=False)
    if result is not None:
        func.out(("  " + _t("error.fallback_not_in_relay_mode")))
    sys.exit(0)


MAINTENANCE = (totp_setup, frontend, fallback)
