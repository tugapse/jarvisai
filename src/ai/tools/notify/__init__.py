"""
Notification tool: desktop notifications so the agent can tell you when something is done.

Enabled by default; disable with "TOOLS_NOTIFY_ENABLED": false in config.json.
"""

from ai.tools.notify.tools import send_notification

CATEGORY = "notify"
DESCRIPTION = "Send a desktop notification to the user, e.g. when a long task is done."
ORDER = 50
TOOLS = [send_notification]
