# Notification tool (`ai/tools/notify/__init__.py`)

This file registers the desktop notification tool, making it available to the agent system.

## Look here to
- How do I enable or disable the desktop notification tool globally?
- Where is the `send_notification` function registered for use by the agent?
- What is the default ordering and category for the notification tool?

## Not here
- The implementation details of sending the notification: found in [ai/tools/notify/tools.md](/ai/tools/notify/tools.md).
- The overall agent execution flow: found in [ai/__init__.md](/ai/__init__.md).

## How it works
### Tool Registration
1. The module defines `CATEGORY`, `DESCRIPTION`, and `ORDER` for the tool.
2. It imports `send_notification` from `ai.tools.notify.tools`.
3. It populates the `TOOLS` list with `send_notification`, registering it under the defined category.

## Changing it
### Modifying Tool Visibility
1. Change the boolean value associated with `TOOLS_NOTIFY_ENABLED` in the configuration file.
2. If changing the tool's priority, modify the `ORDER` variable in this file.
3. If changing the tool's grouping, modify the `CATEGORY` variable in this file.

## Contracts & pitfalls
- The tool is enabled by default unless `TOOLS_NOTIFY_ENABLED` is explicitly set to `false` in the configuration.
- The tool relies on the existence and correct implementation of `send_notification` in [ai/tools/notify/tools.md](/ai/tools/notify/tools.md).

## Configuration
TOOLS_NOTIFY_ENABLED: Controls whether the notification tool is active; defaults to true.
