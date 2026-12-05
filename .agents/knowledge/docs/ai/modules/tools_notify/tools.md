# Notification tool: desktop notifications so the agent can tell you when something is done. (`src/ai/modules/tools_notify/tools.py`)

This file provides the `send_notification` tool, allowing the agent to trigger desktop notifications on the user's system when an event occurs.

## Look here to
- How do I trigger a desktop notification from the agent?
- What are the valid options for `urgency` when calling `send_notification`?
- How can I force the agent to use a terminal bell instead of a desktop notification?
- What happens if the system does not have `notify-send` or `osascript` available?

## Not here
- The definition of the base `tool` interface: see [ai/tools/base.md](/ai/tools/base.md).
- The overall agent execution flow: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Triggering a desktop notification
1. The `send_notification` function is called with `message`, `title`, and optional `urgency`.
2. Input parameters are sanitized: `message` is checked for emptiness, `title` is truncated to 100 characters, and `urgency` is validated against `URGENCY` (low, normal, critical), defaulting to "normal".
3. `_notify_command` determines the appropriate platform command based on `sys.platform`:
    - If Linux and `notify-send` is available, it builds a command using `notify-send`.
    - If macOS (`darwin`) and `osascript` is available, it builds a command using `osascript` with an embedded AppleScript.
    - If no platform-specific notifier is found, the flow proceeds to the terminal bell fallback.
4. If a command is built, `subprocess.run` executes the command, with a 10-second timeout.
5. If execution succeeds (return code 0), it returns `{"status": "SUCCESS", "method": command[0]}`.
6. If execution fails (non-zero return code or exception), it returns `{"status": "FAILED", ...}`.
### Terminal Bell Fallback
1. If `_notify_command` returns `None` (no desktop notifier found), the code attempts to write the ASCII bell character (`\a`) to `sys.__stdout__` and flush it.
2. It returns `{"status": "SUCCESS", "method": "terminal-bell", "note": "No desktop notifier available on this system."}`.

## Changing it
### Changing the Linux notification utility
1. Modify the `sys.platform.startswith("linux")` check within `_notify_command` to check for a different utility name.
2. Update the command list construction in `_notify_command` to match the new utility's required arguments.
3. Ensure the new utility is available in the environment where the agent runs.

### Changing the macOS notification script
1. Modify the `_applescript_str` function to handle different escaping rules if the target script language changes.
2. Update the string formatting within `_notify_command` to construct the new AppleScript syntax.
3. Verify that `shutil.which("osascript")` still correctly identifies the necessary tool.

## Contracts & pitfalls
- The `message` argument must contain content; otherwise, the tool fails immediately.
- The `title` is strictly truncated to 100 characters.
- The `message` is strictly truncated to 1000 characters.
- The `urgency` must be one of "low", "normal", or "critical"; invalid inputs default to "normal".
- The function relies on external system binaries (`notify-send` on Linux, `osascript` on macOS) being present in the system PATH.
- The subprocess call has a hard timeout of 10 seconds.

## Configuration
No configuration.
