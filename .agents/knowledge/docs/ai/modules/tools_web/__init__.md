# Web tools module (`ai/modules/tools_web/__init__.py`)

This file initializes the web tools module, providing access to web search and web page reading capabilities via a `ToolModule` instance.

## Look here to
- How do I enable or disable web tools globally?
- Where is the list of available web tools defined for the system?
- How is the `ToolModule` instance created for the web tools?

## Not here
- The implementation details of `web_search` or `web_read`: see [ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md).
- The definition of `ToolModule`: see [ai/modules/base_module.md](/ai/modules/base_module.md).

## How it works
### Module Initialization
1. The module imports `web_search` and `web_read` from `ai.modules.tools_web.tools`.
2. It defines the `TOOLS` list containing these imported functions.
3. The `create_module` function instantiates and returns a `ToolModule`, passing "tools_web" as the name, `TOOLS` as the tool list, and "web" as the category.

## Changing it
### Adding a new web tool
1. Implement the new tool function in `ai.modules.tools_web.tools`.
2. Add the new function to the `TOOLS` list in `ai/modules/tools_web/__init__.py`.
3. Update the description in `create_module` if the new tool changes the overall module description.

## Contracts & pitfalls
- The module is disabled by default if the `TOOLS_WEB_ENABLED` configuration setting is set to `false` in `config.json`.
- The `TOOLS` list must only contain functions that conform to the expected interface for tools.

## Configuration
TOOLS_WEB_ENABLED: Controls whether web tools are active; defaults to `true` if not explicitly set to `false` in `config.json`.
