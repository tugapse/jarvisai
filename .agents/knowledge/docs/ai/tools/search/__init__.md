# Search tools (`ai/tools/search/__init__.py`)

This file registers the available search tools, defining their category, description, and order within the system.

## Look here to
- How do I enable or disable the search tools globally?
- Where are the specific search functions (`smart_search`, `grep_file`) registered?
- What is the default ordering for search tools compared to other tool categories?

## Not here
- The implementation logic for `smart_search` or `grep_file` ([ai/tools/search/tools.md](/ai/tools/search/tools.md)).
- The overall tool registration mechanism ([ai/tools/__init__.md](/ai/tools/__init__.md)).

## How it works
Definitions only: no runtime flow. This file defines the `CATEGORY`, `DESCRIPTION`, `ORDER`, and `TOOLS` list which aggregates the search functionalities.

## Changing it
### Adding a new search tool
1. Implement the new search function in `ai/tools/search/tools.py`.
2. Add the new function reference to the `TOOLS` list in `ai/tools/search/__init__.py`.
3. Update `DESCRIPTION` if the new tool changes the overall capability.

## Contracts & pitfalls
- The search tools are enabled by default unless `TOOLS_SEARCH_ENABLED` is set to `false` in `config.json`.
- The `ORDER` value (20) dictates the execution sequence relative to other tool categories.

## Configuration
TOOLS_SEARCH_ENABLED: Controls whether search tools are active; default is true.
