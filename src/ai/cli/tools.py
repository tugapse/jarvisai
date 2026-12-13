"""ai tools: your own agent tools."""
import re

from ai.cli.base import SUPPRESS, add_actions, add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a given key and optional keyword arguments.

    :param key: The localization key (e.g., "cli.tools.help.tools").
    :param kwargs: Arbitrary keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"cli.tools.{key}", **kwargs)


NAME = "tools"
HELP = _t("help.tools")
DESCRIPTION = (_t("help.tools_description") + "\n")

DEFAULTS = {"create_tool": None}

LEGACY = {"--create-tool": "ai tools create"}


def register(subparsers, parent):
    """
    Registers the 'tools' command group with the main command parser.

    :param subparsers: The subparsers object to register the command under.
    :param parent: The parent parser object.
    """
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage="%(prog)s ACTION")
    actions = add_actions(parser, "tools_command")
    create = add_command(actions, "create", _t("help.tools_create_description"), usage="%(prog)s NAME")
    create.add_argument("create_tool", metavar="NAME", help=_t("label.create_tool_name"))


def add_legacy(parser):
    """
    Adds the legacy '--create-tool' argument to the parser.

    :param parser: The parser object to modify.
    """
    parser.add_argument("--create-tool", type=str, metavar="TOOL_NAME", help=SUPPRESS)


# --- handlers -----------------------------------------------------------------------

def tool_base_name(raw: str) -> str:
    """
    Generates a valid file and function name from a raw input string.

    The resulting name consists of letters, digits, and underscores. If the raw
    name starts with a digit or '_', a 'tool_' prefix is added. Names starting
    with '_' are ignored by the loader.

    :param raw: The raw string input from the user.
    :return: The sanitized and prefixed base name.
    """
    base = re.sub(r"[^a-zA-Z0-9_]", "", (raw or "").strip().replace(" ", "_").replace("-", "_"))
    base = base.lstrip("_")
    if base and not base[0].isalpha():
        base = f"tool_{base}"
    return base


def build_tool_skeleton(function_name: str) -> str:
    """
    Generates the complete source code skeleton for a new user tool file.

    This skeleton includes the necessary imports, the decorated @tool function,
    and the ToolCategory class structure required for the tool loader.

    :param function_name: The desired name for the tool function.
    :return: A string containing the complete Python source code for the skeleton.
    """
    category = re.sub(r"[^a-z0-9_]", "", function_name.lower()).strip("_")
    if not category or not category[0].isalpha():
        category = f"tools_{category}".rstrip("_")
    category = category[:40]
    if len(category) < 2:
        category = f"{category}_tools"
    class_name = "".join(part.capitalize() for part in category.split("_") if part) + "Tools"
    return f'''"""
User tool: {function_name}. Loaded from <AI folder>/user/tools/ at startup.

Add "{function_name}" to an agent's "tools" list in a pipeline to give it to that agent.
Rules (checked at load time): every @tool belongs to a ToolCategory; the category name is 2-40
lowercase letters, digits or '_'; the description is one line (max 120 characters); each tool has a
docstring with an 'Args:' section.
"""

from ai.tools import ToolCategory, tool
from ai.tools.base import resolve_path  # use it for path parameters: keeps them inside @ROOT


@tool
def {function_name}(argument: str) -> dict:
    """
    Describe what this tool does and when the agent should use it.

    Args:
        argument (string): What this value is, with an example.

    Returns:
        result: what the tool returns, or an error.
    """
    try:
        result = f"Executing {function_name} with: {{argument}}"
        return {{"status": "SUCCESS", "result": result}}
    except Exception as e:
        return {{"status": "FAILED", "error": str(e)}}


class {class_name}(ToolCategory):
    name = "{category}"
    description = "One line: what this group of tools is for."

    def get_category_tools(self):
        return [{function_name}]
'''


def create_tool(prog, args, directory_manager) -> None:
    """
    Handles the creation of a new tool skeleton file based on the provided name.

    This function validates the tool name, determines the correct file path within the
    user tools directory, and writes the predefined skeleton code to disk.

    :param prog: The program name.
    :param args: The parsed command-line arguments containing the tool name.
    :param directory_manager: The service responsible for managing file paths.
    :raises SystemExit: Exits if the tool name is invalid or the file already exists.
    """
    import os
    import sys
    import ai.functions as func
    from ai.color import Color
    if not args.create_tool:
        return

    tool_name = args.create_tool

    base_name = tool_base_name(tool_name)

    if not base_name:
        func.error(_t("error.invalid_tool_name"))
        sys.exit(1)

    filename = f"{base_name}.py"
    function_name = base_name

    user_tools_dir = directory_manager.get_user_tools_directory()
    func.ensure_directory_exists(user_tools_dir)

    file_path = os.path.join(user_tools_dir, filename)

    if os.path.exists(file_path):
        func.error(_t("error.tool_file_exists", file_path=file_path))
        sys.exit(1)

    skeleton_content = build_tool_skeleton(function_name)
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(skeleton_content.strip())

        func.out(_t("status.tool_skeleton_created", GREEN=Color.GREEN, file_path=file_path, RESET=Color.RESET))
        func.out(("    " + _t("status.add_tool_to_pipeline", function_name=function_name)))

    except Exception as e:
        func.error(_t("error.failed_to_create_tool_file", e=e))
        sys.exit(1)

    sys.exit(0)


# Run before the model loads (see ai.cli.run_maintenance).
MAINTENANCE = (create_tool,)