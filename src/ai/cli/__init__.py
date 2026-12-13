"""
The JARVIS command line.

One module per command group (``agent``, ``server``, ``knowledge``...). Each module defines:

- ``register(subparsers, parent)``: its sub-command(s) and options, with their own ``--help``;
- ``DEFAULTS``: the ``args`` attributes it sets, with their default values;
- ``LEGACY`` + ``add_legacy(parser)``: the old top-level flags it replaces (``--agent``,
  ``--server``...). They keep working, hidden from the help, with a one-line notice;
- ``MAINTENANCE``: handlers ``fn(prog, args, directory_manager)`` run before the model loads; each
  returns when its option isn't set, and exits when it did its job. Optionally ``AFTER_MODEL``:
  the same, run once the model is loaded (e.g. ``knowledge build``).

Sub-commands and old flags fill the **same** ``args`` attributes, so the code that acts on them
(``ai.cli_args``) doesn't care which form was typed.

To add a group: write ``ai/cli/<name>.py`` with those names and add it to ``COMMAND_MODULES``.
The agent run, server mode and one-shot answers stay in ``ai.cli_args`` (the dispatcher).
"""
import argparse
import copy
import sys
from typing import List, Optional, Sequence, Tuple

from ai.cli import agent, image, knowledge, localize, mcp, memory, models, ps, server, service, sessions, setup, sprite, tools, voice
from ai.cli.base import DEFAULTS, JarvisHelpFormatter, SUPPRESS, add_common_options, common_parent, title
from ai.color import Color
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given key using the LocaleService.

    :param key: The translation key.
    :param kwargs: Keyword arguments to pass to the translation function.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.main.{key}", **kwargs)


# Order = order in the help.
COMMAND_MODULES = [agent, voice, image, sprite, sessions, ps, knowledge, localize, memory, models, tools, mcp, server, service, setup]


def all_defaults() -> dict:
    """
    Aggregates default arguments from all registered command modules.

    :return: A dictionary containing all combined default arguments.
    """
    defaults = dict(DEFAULTS)
    for module in COMMAND_MODULES:
        defaults.update(module.DEFAULTS)
    return defaults


def legacy_flags() -> dict:
    """
    Aggregates all legacy top-level flags from all registered command modules.

    :return: A dictionary containing all legacy flags.
    """
    flags = {}
    for module in COMMAND_MODULES:
        flags.update(module.LEGACY)
    return flags


def build_parser(version: str = "", description: str = "") -> argparse.ArgumentParser:
    """
    Constructs the main argument parser for the CLI application.

    :param version: The version string to display in the help message.
    :param description: A high-level description of the application.
    :return: An initialized argparse.ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="ai",
        description=description,
        formatter_class=JarvisHelpFormatter,
        usage=f"{Color.CYAN}ai{Color.RESET} [OPTIONS]  |  {Color.CYAN}ai{Color.RESET} COMMAND [OPTIONS]   "
              f"({_t('help.usage_hint')})",
        add_help=False,
        argument_default=SUPPRESS,
        # No prefix matching: a sub-command's --mode is not an abbreviation of the top-level --model.
        allow_abbrev=False,
        epilog=f"{Color.DIM}{_t('help.epilog')}{Color.RESET}",
    )
    general = parser.add_argument_group(title(_t("group.general")))
    general.add_argument("-h", "--help", action="help", help=_t("options.help"))
    general.add_argument("-v", "--version", action="version", version=_t("version.format", version=version),
                         help=_t("options.version"))
    general.add_argument("--show-logo", action="store_true", help=_t("options.show_logo"))

    # Commands first in the help, then the options shared by chat, one-shot runs and the agent.
    parent = common_parent()
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND", title=title(_t("group.commands")), prog="ai")
    for module in COMMAND_MODULES:
        module.register(subparsers, parent)
    add_common_options(parser)
    for module in COMMAND_MODULES:
        module.add_legacy(parser)
    return parser


def _legacy_used(argv: Sequence[str], command: Optional[str]) -> List[str]:
    """
    Determines which legacy top-level flags were used in the provided arguments.

    :param argv: The list of command-line arguments passed to the script.
    :param command: The name of the subcommand being executed, if any.
    :return: A list of names of the legacy flags that were used.
    """
    flags = legacy_flags()
    stop = len(argv)
    if command:
        try:
            stop = list(argv).index(command)
        except ValueError:
            pass
    used = []
    for token in argv[:stop]:
        name = token.split("=", 1)[0]
        if name in flags and name not in used:
            used.append(name)
    return used


def warn_legacy(used: List[str], stream=None) -> None:
    """
    Prints a warning message if any legacy flags were detected and used.

    :param used: A list of legacy flag names that were used.
    :param stream: The stream to write the warning to (defaults to sys.stderr).
    """
    if not used:
        return
    flags = legacy_flags()
    stream = stream or sys.stderr
    hints = ", ".join(f"{flag} -> {flags[flag]}" for flag in used)
    try:
        stream.write(f"{Color.DIM}[ * ] {_t('warning.legacy_flags', hints=hints)}{Color.RESET}\n")
    except Exception:
        pass


def parse_args(argv: Optional[Sequence[str]] = None, version: str = "", description: str = "",
               warn: bool = True) -> Tuple[argparse.ArgumentParser, argparse.Namespace]:
    """
    Parses the command line arguments into a structured namespace object.

    It builds the parser, parses the arguments, and ensures all module defaults are applied.

    :param argv: Optional list of arguments to parse instead of sys.argv[1:].
    :param version: The version string for the help message.
    :param description: The description for the help message.
    :param warn: Whether to issue a warning about legacy flag usage.
    :return: A tuple containing the configured ArgumentParser and the parsed Namespace object.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser(version, description)
    args = parser.parse_args(argv)
    for key, value in all_defaults().items():
        if not hasattr(args, key):
            setattr(args, key, copy.copy(value))
    if warn:
        warn_legacy(_legacy_used(argv, args.command))
    return parser, args


def run_maintenance(prog, args, directory_manager) -> None:
    """
    Executes maintenance handlers that do not require a loaded model.

    Each handler runs, and if it handles the run (i.e., doesn't return early), it exits.

    :param prog: The program object.
    :param args: The parsed arguments namespace.
    :param directory_manager: The directory management utility.
    """
    for module in COMMAND_MODULES:
        for handler in getattr(module, "MAINTENANCE", ()):
            handler(prog, args, directory_manager)


def run_after_model(prog, args, directory_manager) -> None:
    """
    Executes maintenance handlers that require the model to be loaded.

    :param prog: The program object.
    :param args: The parsed arguments namespace.
    :param directory_manager: The directory management utility.
    """
    for module in COMMAND_MODULES:
        for handler in getattr(module, "AFTER_MODEL", ()):
            handler(prog, args, directory_manager)