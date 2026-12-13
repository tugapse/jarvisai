"""ai install and ai config: optional engines and the AI folder's config."""
from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key using the LocaleService.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to format the translation string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.setup.{key}", **kwargs)


DEFAULTS = {"install": False, "overwrite_config": False}

LEGACY = {"--install": "ai install", "--overwrite-config": "ai config reset"}


def register(subparsers, parent):
    """
    Registers the 'install' and 'config' commands with the subparsers object.

    :param subparsers: The subparsers object to register commands against.
    :param parent: The parent object (likely the main parser).
    """
    add_command(subparsers, "install", _t("help.install_description"),
                _t("help.install_details"),
                usage="%(prog)s").set_defaults(install=True)

    config = add_command(subparsers, "config", _t("help.config_description"),
                         (_t("help.config_reset_details") + "\n"), usage="%(prog)s ACTION")
    actions = add_actions(config, "config_command")
    add_command(actions, "reset", _t("help.config_reset_action"),
                usage="%(prog)s").set_defaults(overwrite_config=True)


def add_legacy(parser):
    """
    Adds legacy command-line arguments (--install and --overwrite-config) to the parser.

    :param parser: The argument parser object to modify.
    """
    parser.add_argument("--install", action="store_true", help=SUPPRESS)
    parser.add_argument("--overwrite-config", action="store_true", help=SUPPRESS)


# --- handlers -----------------------------------------------------------------------

def install(prog, args, directory_manager) -> None:
    """
    Handles the installation or updating of necessary engine components.

    This function determines the project root and executes the engine installer script
    either via a subprocess (for frozen executables) or by dynamically importing
    the installer module (for standard Python execution).

    :param prog: The program name.
    :param args: The parsed arguments containing the --install flag.
    :param directory_manager: The directory management utility.
    :raises FileNotFoundError: If required installer or virtual environment files are missing.
    :raises ImportError: If the installer module cannot be loaded.
    :raises SystemExit: Exits after installation is complete or if an error occurs.
    """
    import sys
    import subprocess
    from pathlib import Path
    import ai.functions as func
    if args.install:
        import importlib.util
        if getattr(sys, "frozen", False):
            project_root = Path(sys.executable).resolve().parent.parent
        else:
            project_root = Path(__file__).resolve().parents[3]  # src/ai/cli/setup.py -> repo root

        installer_path = project_root / "scripts" / "install_engines.py"
        if not installer_path.is_file():
            raise FileNotFoundError(
                _t("error.engine_installer_not_found", installer_path=installer_path)
            )

        if getattr(sys, "frozen", False):
            venv_python = project_root / ".venv" / "Scripts" / "python.exe"
            if not venv_python.is_file():
                raise FileNotFoundError(
                    f"Project virtual environment not found at '{venv_python}'. "
                    "Run .\\build.ps1 from the project checkout first."
                )
            subprocess.run(
                [str(venv_python), str(installer_path)],
                cwd=project_root,
                check=True,
            )
            func.out(
                _t("status.engine_installation_updated")
            )
            sys.exit(0)

        spec = importlib.util.spec_from_file_location("install_engines", installer_path)
        if spec is None or spec.loader is None:
            raise ImportError(_t("error.installer_load_failed", installer_path=installer_path))

        installer_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer_module)
        installer_module.main_menu()
        sys.exit(0)


MAINTENANCE = (install,)