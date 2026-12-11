# Built-in Tool Registry (`src/ai/tools/builtin.py`)

This file discovers and registers built-in tool categories defined across subpackages within `ai/tools/`, allowing the system to load tool sets like "web".

## Look here to
- How to discover all available tool categories defined in `ai/tools/`?
- What is the exact module name corresponding to a category string (e.g., "web")?
- How to instantiate a `ToolModule` for a specific built-in category?
- Where is the logic that scans `ai.tools` for packages defining `TOOLS`?

## Not here
- The specific implementation details of the tools themselves (e.g., `web_search` or `web_read`): these are in packages like [ai/tools/web/tools.md](/ai/tools/web/tools.md).
- The definition of `ToolModule`: this is in [ai/modules/base_module.md](/ai/modules/base_module.md).
- The configuration settings that enable/disable categories: these are read from `config.json` (not shown here).

## How it works
### Discovering Tool Categories
1. `categories()` is called, which uses `pkgutil.iter_modules` on `ai.tools.__path__` to find subpackages.
2. It filters for packages that possess a `TOOLS` attribute.
3. For each valid package, it collects the `ORDER`, `CATEGORY`, and package name.
4. The results are sorted by `ORDER` then name, and returned as a tuple of category names.

### Creating a Tool Module
1. `create_module(category)` is called with a category string (e.g., "web").
2. The module name is derived by removing the `MODULE_PREFIX` ("tools_") from the input category.
3. `importlib.import_module` loads the corresponding package (e.g., `ai.tools.web`).
4. A `ToolModule` instance is created using `ToolModule` from [ai/modules/base_module.md](/ai/modules/base_module.md), passing the module name, the loaded `TOOLS` list, and category/description attributes found on the package.

## Changing it
### Adding a new tool category (e.g., "database")
1. Create a new package directory under `ai/tools/database/`.
2. In `ai/tools/database/__init__.py`, define `CATEGORY = "database"`, `DESCRIPTION`, `ORDER`, and `TOOLS = [...]` pointing to the actual tools.
3. Ensure the new category is discoverable by the system scanning `ai.tools`.

## Contracts & pitfalls
- Packages must define `TOOLS` (a list) to be discovered as a tool category.
- The `ORDER` attribute defaults to 1000 if not present, affecting category sorting.
- The `categories()` function is decorated with `@lru_cache(maxsize=1)`, meaning category discovery is memoized and only runs once per process lifetime.
- The `create_module` function relies on the category string matching the package name structure (e.g., "web" maps to `ai.tools.web`).

## Configuration
No configuration.
