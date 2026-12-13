"""ai agent: run the agent pipeline (interactive chat, one-shot, resume)."""
from ai.cli.base import SUPPRESS, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string from the LocaleService.

    Args:
        key: The translation key to look up.
        **kwargs: Additional keyword arguments to pass to the translation.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.agent.{key}", **kwargs)


NAME = "agent"
HELP = _t("help.summary")
DESCRIPTION = _t("help.description")

DEFAULTS = {"agent": False, "resume": None, "pipeline": None, "session_id": None, "knowledge": None}

# Old top-level flag -> what to type now (shown in the deprecation notice).
LEGACY = {
    "--agent": "ai agent",
    "--resume": "ai agent --resume", "-r": "ai agent --resume",
    "--pipeline": "ai agent --pipeline", "-ppl": "ai agent --pipeline",
    "--session-id": "ai agent --session-id",
    "--knowledge": "ai agent --knowledge", "-kb": "ai agent --knowledge",
}


def _add_options(group, hidden: bool = False):
    """
    Adds standard agent command-line options to the provided argument group.

    Args:
        group: The argparse ArgumentGroup to which options will be added.
        hidden: If True, the options will be hidden from help output.
    """
    h = (lambda text: SUPPRESS) if hidden else (lambda text: text)
    group.add_argument("--resume", "-r", nargs="?", const="", metavar="SESSION_ID",
                       help=h(_t("options.resume")))
    group.add_argument("--pipeline", "-ppl", type=str, metavar="NAME",
                       help=h(_t("options.pipeline")))
    group.add_argument("--session-id", type=str, metavar="ID", help=h(_t("options.session_id")))
    group.add_argument("--full-access", "--yes", dest="full_access", action="store_true",
                       help=h(_t("options.full_access")))
    group.add_argument("--no-share", dest="no_share", action="store_true",
                       help=h(_t("options.no_share")))
    group.add_argument("--knowledge", "-kb", action="append", metavar="PATH",
                       help=h(_t("options.knowledge")))


def register(subparsers, parent):
    """
    Registers the 'agent' command with the main subparsers object.

    Args:
        subparsers: The argparse object containing subparsers.
        parent: The parent parser object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, parents=[parent],
                         usage="%(prog)s [-m MSG | -t TASK] [--resume [ID]] [--pipeline NAME] [OPTIONS]")
    _add_options(parser.add_argument_group(_t("group.agent")))
    parser.set_defaults(agent=True)


def add_legacy(parser):
    """
    Adds deprecated, legacy flags to the parser for backward compatibility.

    Args:
        parser: The argparse parser object to which legacy flags are added.
    """
    parser.add_argument("--agent", action="store_true", help=SUPPRESS)
    _add_options(parser, hidden=True)


MAINTENANCE = ()