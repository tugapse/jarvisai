# Web Tools (`ai/tools/web/__init__.py`)

This file registers the web search and web reading tools, defining their category, description, and order for the system.

## Look here to
- How do I enable or disable web tools globally?
- Where is the list of available web tools defined?
- What is the default ordering for web tools compared to other tool categories?

## Not here
- The specific implementation logic for `web_search` or `web_read` ([ai/tools/web/tools.md](/ai/tools/web/tools.md)).
- The global configuration loading mechanism ([ai/__init__.md](/ai/__init__.md)).

## How it works
### Tool Registration
1. The module defines `CATEGORY` as "web", `DESCRIPTION` as "Search the web and read web pages as clean text.", and `ORDER` as 40.
2. The `TOOLS` list is populated with references to `web_search` and `web_read` imported from `ai.tools.web.tools`.

## Changing it
### Adding a new web tool
1. Implement the new tool function in `ai/tools/web/tools.py`.
2. Import the new tool into `ai/tools/web/__init__.py`.
3. Append the new tool to the `TOOLS` list in `ai/tools/web/__init__.py`.

## Contracts & pitfalls
- The tools are enabled by default unless `TOOLS_WEB_ENABLED` is set to `false` in `config.json`.
- The `ORDER` value (40) dictates the tool's precedence relative to other tool categories.

## Configuration
TOOLS_WEB_ENABLED: Controls whether web tools are active; defaults to true.
