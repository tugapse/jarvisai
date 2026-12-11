"""``ai sessions``: saved agent sessions of this folder."""
from ai.cli import ps
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.sessions.{key}", **kwargs)


NAME = "sessions"
HELP = _t("help.sessions")
DESCRIPTION = (_t("help.sessions_description") + "\n")

DEFAULTS = {"list_sessions": False}

LEGACY = {"--list-sessions": "ai sessions list", "-ls": "ai sessions list"}


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "sessions_command")
    add_command(actions, "list", _t("help.sessions_list")).set_defaults(list_sessions=True)
    running = add_command(actions, "running", _t("help.sessions_running"),
                          usage="%(prog)s [--json]")
    ps.add_json_option(running)
    running.set_defaults(list_running=True)


def add_legacy(parser):
    parser.add_argument("--list-sessions", "-ls", action="store_true", help=SUPPRESS)


# --- handlers -----------------------------------------------------------------------

def list_sessions(prog, args, directory_manager) -> None:
    """
    Lists all active agent sessions found in the current working directory.

    :param args: The parsed command-line arguments containing the --list-sessions flag.
    :raises SystemExit: Exits after displaying the session list or a 'not found' message.
    """
    import os
    import sys
    import ai.functions as func
    from ai.agents.session_manager import AgentSessionManager
    if args.list_sessions:
        sessions = AgentSessionManager.list_sessions(os.getcwd())
        if not sessions:
            func.out(_t("status.no_sessions_found"), level="INFO")
            sys.exit(0)

        func.out(_t("status.agent_sessions"), level="INFO")
        for session in sessions:
            func.out(_t("status.session_details", session=session['session_id'], session1=session.get('user_request', 'N/A')), level="INFO")
        sys.exit(0)


MAINTENANCE = (list_sessions,)
