"""``ai mcp``: see the configured MCP servers, turn them on/off, and login/logout OAuth servers."""
from ai.cli.base import add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.mcp.{key}", **kwargs)


NAME = "mcp"
HELP = _t("help.mcp_list")
DESCRIPTION = (_t("help.mcp_description") + "\n")

DEFAULTS = {"mcp_action": None, "mcp_server": None}

LEGACY = {}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "mcp_command")
    add_command(actions, "list", _t("help.mcp_list_command"), usage="%(prog)s").set_defaults(mcp_action="list")
    for action, text in (
        ("enable", _t("help.mcp_enable_description")),
        ("disable", _t("help.mcp_disable_description")),
        ("login", _t("help.mcp_login_description")),
        ("logout", _t("help.mcp_logout_description")),
    ):
        sub = add_command(actions, action, text, usage="%(prog)s NAME")
        sub.add_argument("mcp_server", metavar="NAME")
        sub.set_defaults(mcp_action=action)


def add_legacy(parser):
    pass


# --- handlers -----------------------------------------------------------------------

def mcp_command(prog, args, directory_manager) -> None:
    """``ai mcp list|enable|disable|login|logout``: manages MCP servers and exits."""
    action = getattr(args, "mcp_action", None)
    if not action:
        return
    import sys
    import ai.functions as func
    from ai.color import Color
    from ai.tools.mcp import config as mcp_config

    token_dir = mcp_config.tokens_dir(directory_manager)
    servers = mcp_config.load_servers(directory_manager)

    if action == "list":
        rows = mcp_config.describe(servers, token_dir=token_dir)
        if not rows:
            func.out(_t("status.no_servers_configured"))
        for row in rows:
            state = f"{Color.GREEN}enabled{Color.RESET} " if row["enabled"] else f"{Color.DIM}disabled{Color.RESET}"
            ask = "" if row["auto_allow"] else ("  " + _t("status.auto_allow_prompt"))
            auth_note = ""
            if row["auth"] == "oauth":
                auth_note = "  " + (_t("status.oauth_authorized") if row["authorized"] else _t("status.oauth_login_required"))
            func.out(f"  {row['name']:<14} {state}  [{row['transport']}] {row['description']}{ask}{auth_note}")
            func.out(f"  {'':<14} {Color.DIM}{row['command']}{Color.RESET}")
        func.out(("\n" + _t("status.config_files", directory_manager=', '.join(mcp_config.config_paths(directory_manager)))))
        sys.exit(0)

    if action in ("login", "logout"):
        name = args.mcp_server
        details = servers.get(name)
        if not details:
            func.error(_t("error.mcp_server_not_found", mcp_server=name))
            sys.exit(1)
        if mcp_config.transport_of(details) != "http":
            func.error(_t("error.mcp_not_http", mcp_server=name))
            sys.exit(1)

        from ai.tools.mcp.oauth import FileTokenStorage, run_oauth_login

        if action == "logout":
            cleared = FileTokenStorage(token_dir, name).clear()
            func.out(_t("status.oauth_logout_done", mcp_server=name) if cleared else _t("status.oauth_no_token", mcp_server=name))
            sys.exit(0)

        try:
            tool_count = run_oauth_login(
                name,
                details,
                token_dir,
                on_url=lambda url: func.out(_t("status.oauth_open_browser", url=url)),
            )
        except Exception as e:
            func.error(_t("error.oauth_login_failed", mcp_server=name, reason=str(e)))
            sys.exit(1)
        func.out(_t("status.oauth_login_success", mcp_server=name, count=tool_count))
        sys.exit(0)

    try:
        path = mcp_config.set_enabled(args.mcp_server, action == "enable", directory_manager)
    except KeyError:
        func.error(_t("error.mcp_server_not_found", mcp_server=args.mcp_server))
        sys.exit(1)
    func.out(_t("status.server_action_success", mcp_server=args.mcp_server, action=action, path=path))
    sys.exit(0)


MAINTENANCE = (mcp_command,)
