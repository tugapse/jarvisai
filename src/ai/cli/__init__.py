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

from ai.cli import agent, image, knowledge, localize, mcp, memory, mesh3d, models, ps, server, service, sessions, setup, tools, voice
from ai.cli.base import DEFAULTS, JarvisHelpFormatter, SUPPRESS, add_common_options, common_parent, title
from ai.color import Color
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.main.{key}", **kwargs)


# Order = order in the help.
COMMAND_MODULES = [agent, voice, image, mesh3d, sessions, ps, knowledge, localize, memory, models, tools, mcp, server, service, setup]


def all_defaults() -> dict:
    defaults = dict(DEFAULTS)
    for module in COMMAND_MODULES:
        defaults.update(module.DEFAULTS)
    return defaults


def legacy_flags() -> dict:
    flags = {}
    for module in COMMAND_MODULES:
        flags.update(module.LEGACY)
    return flags


def build_parser(version: str = "", description: str = "") -> argparse.ArgumentParser:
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
    from ai.modules.images.images_module import is_images_installed
    from ai.modules.mesh3d.mesh3d_module import is_mesh3d_installed
    for module in COMMAND_MODULES:
        if module is image and not is_images_installed():
            continue
        if module is mesh3d and not is_mesh3d_installed():
            continue
        module.register(subparsers, parent)
    add_common_options(parser)
    for module in COMMAND_MODULES:
        if module is image and not is_images_installed():
            continue
        if module is mesh3d and not is_mesh3d_installed():
            continue
        module.add_legacy(parser)
    return parser


def _legacy_used(argv: Sequence[str], command: Optional[str]) -> List[str]:
    """Old top-level flags typed before the sub-command (or anywhere, when there is none)."""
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
    """Parses the command line into the ``args`` the rest of JARVIS expects."""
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
    """Runs the command handlers that don't need a model (each exits when it handled the run)."""
    for module in COMMAND_MODULES:
        for handler in getattr(module, "MAINTENANCE", ()):
            handler(prog, args, directory_manager)


def run_after_model(prog, args, directory_manager) -> None:
    """Runs the command handlers that need the loaded model."""
    for module in COMMAND_MODULES:
        for handler in getattr(module, "AFTER_MODEL", ()):
            handler(prog, args, directory_manager)