# Notification tool (`src/ai/tools/notify/tools.py`)

This file provides the `send_notification` tool, which executes platform-specific commands to display desktop notifications to the user.

## Look here to
- How do I trigger a desktop notification when a long task finishes?
- What are the valid options for `urgency` when calling `send_notification`?
- How can I ensure the notification title is truncated correctly?
- Where is the logic to fall back to a terminal bell if no desktop notifier is found?

## Not here
- The definition of the base `tool` class: see [ai/tools/base.md](/ai/tools/base.md).
- The overall structure of the `ai` package: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Sending a desktop notification
1. `send_notification` receives `kwargs` (message, title, urgency).
2. It validates and sanitizes inputs: checks for message presence, truncates title to 100 chars, truncates message to 1000 chars, and normalizes `urgency` against `URGENCY`.
3. `_notify_command` determines the correct platform command:
    - If Linux and `notify-send` is available, it returns the `notify-send` command list.
    - If macOS and `osascript` is available, it constructs and returns the `osascript` command list.
    - Otherwise, it returns `None`.
4. If `command` is `None`, the function writes a terminal bell (`\a`) to `sys.__stdout__` and returns a success status with method "terminal-bell".
5. If a command exists, `subprocess.run` executes it with a 10-second timeout.
6. If execution fails (exception or non-zero return code), it returns a FAILED status with the error details.
7. If successful, it returns a SUCCESS status indicating the method used (e.g., "notify-send" or "osascript").

## Changing it
### Changing the Linux notification command
1. Modify the `if sys.platform.startswith("linux")` block in `_notify_command`.
2. Update the arguments passed to `notify-send` if the required flags change.
3. Ensure the `shutil.which("notify-send")` check remains to prevent execution on systems without the utility.

### Changing the macOS notification script
1. Modify the `if sys.platform == "darwin"` block in `_notify_command`.
2. Adjust the structure of the AppleScript string construction within `_notify_command` or the helper `_applescript_str`.
3. Verify that `_applescript_str` correctly escapes quotes and backslashes for the target shell.

## Contracts & pitfalls
- The `urgency` string must be one of "low", "normal", or "critical" to avoid defaulting to "normal".
- The `title` is strictly truncated to 100 characters before being passed to the notification system.
- The `message` is strictly truncated to 1000 characters.
- If no desktop notifier is found, the fallback is writing a terminal bell (`\a`) to `sys.__stdout__`.
- The subprocess execution has a hard timeout of 10 seconds.

## Configuration
No configuration.
