"""
Web tools: search the web and read pages as clean text, without launching a browser.

Enabled by default; disable with "TOOLS_WEB_ENABLED": false in config.json.
"""

from ai.tools.web.tools import web_search, web_read

CATEGORY = "web"
DESCRIPTION = "Search the web and read web pages as clean text."
ORDER = 40
TOOLS = [web_search, web_read]
