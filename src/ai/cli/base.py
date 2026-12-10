import argparse

from ai.color import Color
from ai.services.locale_service import LocaleService

SUPPRESS = argparse.SUPPRESS

DEFAULTS = {
    "command": None,
    "msg": None, "model": None, "local": False, "system": None, "system_file": None,
    "file": None, "image": None, "load_folder": None, "ext": None,
    "task": None, "task_file": None, "output_file": None,
    "show_logo": False, "print_chat": None, "print_log": False, "print_debug": False,
    "no_out": False, "no_think_anim": False, "debug_console": False,
}

def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.base.{key}", **kwargs)


class JarvisHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Keeps descriptions aligned and leaves hand-written text as it is."""

    def __init__(self, prog):
        super().__init__(prog, max_help_position=46, width=150)


def title(text: str) -> str:
    return f"{Color.CYAN}{text}{Color.RESET}"


def add_common_options(parser: argparse.ArgumentParser) -> None:
    """Options shared by the chat, one-shot runs and the agent: message, model, context, output."""
    basics = parser.add_argument_group(title(_t("group.message_model")))
    basics.add_argument("--msg", "-m", type=str, help=_t("help.msg"))
    basics.add_argument("--model", "-md", type=str, help=_t("help.model"))
    basics.add_argument("--local", action="store_true", help=_t("help.local"))
    basics.add_argument("--system", "-s", type=str, help=_t("help.system"))
    basics.add_argument("--system-file", "-sf", type=str, help=_t("help.system_file"))
    basics.add_argument("--task", "-t", type=str, help=_t("help.task"))
    basics.add_argument("--task-file", "-tf", type=str, help=_t("help.task_file"))
    basics.add_argument("--output-file", "-o", type=str, help=_t("help.output_file"))

    context = parser.add_argument_group(title(_t("group.files_context")))
    context.add_argument("--file", "-f", type=str, help=_t("help.file"))
    context.add_argument("--image", "-i", type=str, help=_t("help.image"))
    context.add_argument("--load-folder", "-D", type=str, help=_t("help.load_folder"))
    context.add_argument("--ext", "-e", type=str, help=_t("help.ext"))

    output = parser.add_argument_group(title(_t("group.output_debug")))
    output.add_argument("--print-chat", "-p", type=str, help=_t("help.print_chat"))
    output.add_argument("--print-log", "-pl", action="store_true", help=_t("help.print_log"))
    output.add_argument("--print-debug", "-pdb", action="store_true", help=_t("help.print_debug"))
    output.add_argument("--no-out", "-q", action="store_true", help=_t("help.no_out"))
    output.add_argument("--no-think-anim", "-nta", action="store_true", help=_t("help.no_think_anim"))
    output.add_argument("--debug-console", "-dc", action="store_true", help=_t("help.debug_console"))


def common_parent() -> argparse.ArgumentParser:
    """A parent parser with the common options, for sub-commands that accept them (e.g. ``agent``)."""
    parent = argparse.ArgumentParser(add_help=False, argument_default=SUPPRESS)
    add_common_options(parent)
    return parent


def add_command(
    subparsers,
    name: str,
    help_text: str,
    description: str = "",
    parents=None,
    usage: str | None = None,
    **kwargs,
) -> argparse.ArgumentParser:
    """A sub-command parser with the JARVIS formatter, a short usage line and suppressed defaults."""
    return subparsers.add_parser(
        name,
        help=help_text,
        description=description or help_text,
        parents=parents or [],
        usage=usage or _t("usage.default"),
        formatter_class=JarvisHelpFormatter,
        argument_default=SUPPRESS,
        **kwargs,
    )


def add_actions(parser: argparse.ArgumentParser, dest: str, required: bool = True):
    """Nested sub-commands (``ai knowledge build``): their usage reads ``ai knowledge <action>``."""
    return parser.add_subparsers(
        dest=dest,
        metavar=_t("actions.metavar"),
        required=required,
        prog=parser.prog,
        title=_t("actions.title"),
    )