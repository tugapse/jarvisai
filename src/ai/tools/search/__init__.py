"""
Search tools: find files and content across the project, or inside one file.

Enabled by default; disable with "TOOLS_SEARCH_ENABLED": false in config.json.
"""

from ai.tools.search.tools import smart_search, grep_file

CATEGORY = "search"
DESCRIPTION = "Find files and text across the whole project, or lines inside one file."
ORDER = 20
TOOLS = [smart_search, grep_file]
