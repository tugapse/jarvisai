"""``ai mcp``: see the configured MCP servers and turn them on or off."""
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
    for action, text in (("enable", _t("help.mcp_enable_description")), ("disable", _t("help.mcp_disable_description"))):
        sub = add_command(actions, action, text, usage="%(prog)s NAME")
        sub.add_argument("mcp_server", metavar="NAME")
        sub.set_defaults(mcp_action=action)


def add_legacy(parser):
    pass


# --- handlers -----------------------------------------------------------------------

def mcp_command(prog, args, directory_manager) -> None:
    """``ai mcp list|enable|disable``: reads/writes the user's mcp_config.json and exits."""
    action = getattr(args, "mcp_action", None)
    if not action:
        return
    import sys
    import ai.functions as func
    from ai.color import Color
    from ai.tools.mcp import config as mcp_config

    if action == "list":
        rows = mcp_config.describe(mcp_config.load_servers(directory_manager))
        if not rows:
            func.out(_t("status.no_servers_configured"))
        for row in rows:
            state = f"{Color.GREEN}enabled{Color.RESET} " if row["enabled"] else f"{Color.DIM}disabled{Color.RESET}"
            ask = "" if row["auto_allow"] else ("  " + _t("status.auto_allow_prompt"))
            func.out(f"  {row['name']:<14} {state}  {row['description']}{ask}")
            func.out(f"  {'':<14} {Color.DIM}{row['command']}{Color.RESET}")
        func.out(("\n" + _t("status.config_files", directory_manager=', '.join(mcp_config.config_paths(directory_manager)))))
        sys.exit(0)

    try:
        path = mcp_config.set_enabled(args.mcp_server, action == "enable", directory_manager)
    except KeyError:
        func.error(_t("error.mcp_server_not_found", mcp_server=args.mcp_server))
        sys.exit(1)
    func.out(_t("status.server_action_success", mcp_server=args.mcp_server, action=action, path=path))
    sys.exit(0)


MAINTENANCE = (mcp_command,)
