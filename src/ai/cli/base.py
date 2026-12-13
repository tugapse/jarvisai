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
    """
    Translates a given key using the LocaleService.

    Args:
        key: The translation key string.
        **kwargs: Additional keyword arguments to pass to the translation service.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"cli.base.{key}", **kwargs)


class JarvisHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """
    Custom formatter for argparse that maintains alignment and preserves custom text
    within help descriptions.
    """

    def __init__(self, prog):
        """
        Initializes the formatter with a specific program name and width constraints.

        Args:
            prog: The program name string.
        """
        super().__init__(prog, max_help_position=46, width=150)


def title(text: str) -> str:
    """
    Wraps the provided text with cyan color codes for display.

    Args:
        text: The string to be colored.

    Returns:
        The colored string.
    """
    return f"{Color.CYAN}{text}{Color.RESET}"


def add_common_options(parser: argparse.ArgumentParser) -> None:
    """
    Adds a standardized set of common command-line options to the given parser.

    These options cover message content, model selection, context files, and
    various output/debugging flags, and are shared across different CLI modes.

    Args:
        parser: The ArgumentParser instance to which options will be added.
    """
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
    """
    Creates and returns a parent ArgumentParser containing all common options.

    This parser is designed to be used as a parent for sub-commands that need
    access to the standard set of CLI arguments (e.g., chat, agent).

    Returns:
        argparse.ArgumentParser: The parser configured with common options.
    """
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
    """
    Adds a specific sub-command parser to the main parser group.

    This function configures the sub-command with the custom JarvisHelpFormatter,
    suppresses default argument values, and applies provided usage and description.

    Args:
        subparsers: The subparsers object to which the new command will be added.
        name: The name of the sub-command (e.g., 'chat', 'agent').
        help_text: The short help text displayed in the main help menu.
        description: A longer description for the command. Defaults to help_text.
        parents: A list of parent parsers whose arguments should be inherited.
        usage: A custom usage string. Defaults to a translated default.
        **kwargs: Additional keyword arguments passed directly to add_parser.

    Returns:
        argparse.ArgumentParser: The newly created sub-command parser instance.
    """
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
    """
    Adds a nested sub-parser group (actions) to the given parser.

    This is typically used for commands that require a further action selection,
    such as 'ai knowledge build <action>'.

    Args:
        parser: The ArgumentParser instance to which the action group will be added.
        dest: The attribute name where the selected action will be stored.
        required: Whether an action must be provided by the user. Defaults to True.

    Returns:
        argparse.ArgumentParser: The subparsers object for the nested actions.
    """
    return parser.add_subparsers(
        dest=dest,
        metavar=_t("actions.metavar"),
        required=required,
        prog=parser.prog,
        title=_t("actions.title"),
    )