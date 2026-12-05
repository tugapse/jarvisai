# Notification tool (`ai/modules/tools_notify/__init__.py`)

This file registers the desktop notification tool (`send_notification`) as part of the `tools_notify` module, making it available to the agent system.

## Look here to
- How do I enable or disable the desktop notification tool?
- Where is the `send_notification` function registered for use by the agent?
- How do I modify the category or description of the `tools_notify` module?

## Not here
- The specific implementation details of sending a notification: found in [ai/modules/tools_notify/tools.md](/ai/modules/tools_notify/tools.md).
- The base class definition for modules: found in [ai/modules/base_module.md](/ai/modules/base_module.md).

## How it works
### Module Initialization
1. The `create_module` function is called to instantiate a `ToolModule`.
2. It initializes the module with the name "tools_notify", the list of available tools (`TOOLS`), and sets the category to "notify".
3. The resulting `ToolModule` instance is returned.

## Changing it
### Modifying the available tools
1. Edit the `TOOLS` list within `ai/modules/tools_notify/__init__.py`.
2. Add or remove references to functions imported from `ai.modules.tools_notify.tools`.

### Changing the module metadata
1. Update the arguments passed to `ToolModule` inside `create_module()` in `ai/modules/tools_notify/__init__.py` to change the category or description.

## Contracts & pitfalls
- The module is enabled by default unless `TOOLS_NOTIFY_ENABLED` is set to `false` in `config.json`.
- The `TOOLS` list must contain valid callable references to tools defined in `ai.modules.tools_notify.tools`.

## Configuration
TOOLS_NOTIFY_ENABLED: Controls whether the notification tool is active; default is true.
