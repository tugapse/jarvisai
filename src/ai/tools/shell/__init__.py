"""
Shell tool: run non-interactive commands in the project.

Enabled by default; disable with "TOOLS_SHELL_ENABLED": false in config.json.
"""

from ai.tools.shell.tools import execute_command

CATEGORY = "shell"
DESCRIPTION = "Run non-interactive shell commands in the project (tests, builds, git, scripts)."
ORDER = 30
TOOLS = [execute_command]
