"""
Filesystem tools: list, read, write, patch and delete project files.

Enabled by default; disable with "TOOLS_FILESYSTEM_ENABLED": false in config.json.
"""

from ai.tools.filesystem.tools import read_dir, read_file, read_files, write_file, patch_file, delete_file

CATEGORY = "filesystem"
DESCRIPTION = "List folders and read, write, patch or delete project files."
ORDER = 10
TOOLS = [read_dir, read_file, read_files, write_file, patch_file, delete_file]
