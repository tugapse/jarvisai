# Tools Search Module (`ai/modules/tools_search/__init__.py`)

This file registers the `tools_search` module, providing access to search functionality across the project or within specific files.

## Look here to
- How do I enable or disable the project-wide search tools?
- Where is the list of available search functions (`smart_search`, `grep_file`) defined for this module?
- How is the `ToolModule` instance created and registered for `tools_search`?

## Not here
- The implementation details of `smart_search` or `grep_file`: see [ai/modules/tools_search/tools.md](/ai/modules/tools_search/tools.md).
- The definition of the base module class: see [ai/modules/base_module.md](/ai/modules/base_module.md).

## How it works
### Module Initialization
1. The `TOOLS` list is populated by importing `smart_search` and `grep_file` from `ai.modules.tools_search.tools`.
2. The `create_module` function instantiates `ToolModule`, passing "tools_search" as the name, the `TOOLS` list, and setting the category to "search".
3. This instance is returned, making the module available for registration.

## Changing it
### Adding a new search tool
1. Import the new search function from its source file.
2. Add the new function to the `TOOLS` list in `ai/modules/tools_search/__init__.py`.
3. Update the `description` in `create_module` if the new tool changes the module's overall capability.

## Contracts & pitfalls
- The module is disabled globally if `TOOLS_SEARCH_ENABLED` is set to `false` in `config.json`.
- The `create_module` function must return an instance of `ToolModule` as defined in [ai/modules/base_module.md](/ai/modules/base_module.md).

## Configuration
TOOLS_SEARCH_ENABLED: Controls whether the tools search functionality is active; defaults to true.
