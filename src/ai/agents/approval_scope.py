"""What an "always" answer to a permission request covers.

Answering "always" used to approve the whole tool for the rest of the session: one "always" on
``execute_command: ls`` also approved ``rm -rf``. Now it covers:

- shell commands: the same program and sub-command (``git status`` → every ``git status ...``, but
  not ``git push``); a command approved without a sub-command (``ls -la``) covers that program;
  Commands with shell operators (``;``, ``&&``, ``|``, ``>``, ``$(``...) are never remembered;
- file tools: the same tool in the same folder (and folders below it);
- tools that must always ask (``enable_mcp_server``): never remembered;
- anything else: the whole tool, as before.

Rules are plain strings so they can be saved with the session: ``"tool"`` (whole tool),
``"tool|cmd:git status"``, ``"tool|dir:/abs/folder"``.
"""
import os
import re
import shlex
from typing import Any, Dict, Iterable, Optional
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a key from the LocaleService.

    Args:
        key: The localization key to look up.
        **kwargs: Additional keyword arguments to pass to the locale service.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"agents.approval_scope.{key}", **kwargs)


SHELL_TOOLS = ("execute_command",)
FILE_TOOLS = ("write_file", "patch_file", "delete_file")
_SHELL_OPERATORS = re.compile(r"[;&|<>`\n]|\$\(")
_SUBCOMMAND = re.compile(r"^[A-Za-z][\w.:-]*$")


def _path(params: Dict[str, Any]) -> Optional[str]:
    """
    Normalizes and resolves a path provided in the parameters.

    Handles special prefixes like "@ROOT" and converts the path to an absolute, normalized form.

    Args:
        params: A dictionary containing path information (e.g., 'path' or 'filepath').

    Returns:
        The absolute, normalized path as a string, or None if no valid path is found.
    """
    raw = params.get("path") or params.get("filepath")
    if not isinstance(raw, str) or not raw.strip():
        return None
    raw = raw.strip()
    if raw.startswith("@ROOT"):
        raw = "." + raw[len("@ROOT"):]
    return os.path.normpath(os.path.abspath(raw))


def command_prefix(command: Any) -> Optional[str]:
    """
    Determines the specific command prefix for a shell command that can be remembered.

    If the command contains shell operators, or is invalid, it returns None.
    It captures the base program and, optionally, the first subcommand if it matches the pattern.

    Args:
        command: The command string to analyze.

    Returns:
        A string representing the command prefix (e.g., "git status" or "ls"), or None.
    """
    if not isinstance(command, str) or not command.strip() or _SHELL_OPERATORS.search(command):
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if not tokens:
        return None
    prefix = [tokens[0]]
    if len(tokens) > 1 and _SUBCOMMAND.match(tokens[1]):
        prefix.append(tokens[1])
    return " ".join(prefix)


def rule_for(tool: str, params: Dict[str, Any], never_remember: Iterable[str] = ()) -> Optional[str]:
    """
    Generates the specific rule string that an "always" approval adds for a given tool call.

    This rule specifies the scope (command prefix or directory) if the tool supports it,
    or defaults to the whole tool name if no specific scope can be determined.

    Args:
        tool: The name of the tool being called.
        params: A dictionary containing parameters for the tool call (e.g., 'command' or 'path').
        never_remember: An iterable of tool names that should never generate a rule.

    Returns:
        A rule string (e.g., "tool|cmd:prefix" or "tool|dir:path") or None if no rule can be generated.
    """
    params = params if isinstance(params, dict) else {}
    if tool in never_remember:
        return None
    if tool in SHELL_TOOLS:
        prefix = command_prefix(params.get("command"))
        return f"{tool}|cmd:{prefix}" if prefix else None
    if tool in FILE_TOOLS:
        path = _path(params)
        return f"{tool}|dir:{os.path.dirname(path)}" if path else None
    return tool


def is_allowed(tool: str, params: Dict[str, Any], rules: Iterable[str]) -> bool:
    """
    Checks if a specific tool call is covered by any of the remembered permission rules.

    Args:
        tool: The name of the tool being called.
        params: A dictionary containing parameters for the tool call.
        rules: An iterable of previously established permission rule strings.

    Returns:
        True if the tool call is covered by a rule, False otherwise.
    """
    params = params if isinstance(params, dict) else {}
    rules = set(rules)
    if tool in rules:
        return True
    if tool in SHELL_TOOLS:
        prefix = command_prefix(params.get("command"))
        if not prefix:
            return False
        program = prefix.split(" ", 1)[0]
        # "cmd:ls" covers every ls; "cmd:git status" only git status
        return f"{tool}|cmd:{prefix}" in rules or f"{tool}|cmd:{program}" in rules
    if tool in FILE_TOOLS:
        path = _path(params)
        if not path:
            return False
        folder = os.path.dirname(path)
        marker = f"{tool}|dir:"
        for rule in rules:
            if rule.startswith(marker):
                allowed = rule[len(marker):]
                if folder == allowed or folder.startswith(allowed.rstrip(os.sep) + os.sep):
                    return True
    return False


def describe(rule: Optional[str]) -> str:
    """
    Generates a user-friendly description of what a given permission rule covers.

    Args:
        rule: The rule string generated by rule_for, or None if no rule exists.

    Returns:
        A descriptive string explaining the scope of the permission.
    """
    if not rule:
        return _t("help.describe_no_rule")
    tool, _, scope = rule.partition("|")
    if scope.startswith("cmd:"):
        return _t("help.describe_cmd", scope=scope[4:])
    if scope.startswith("dir:"):
        return f"{tool} in {scope[4:]}"
    return _t("help.describe_all", tool=tool)