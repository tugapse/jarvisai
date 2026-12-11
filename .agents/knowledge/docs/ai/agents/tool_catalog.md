# ToolCatalog (`src/ai/agents/tool_catalog.py`)

This file manages how an agent perceives its available tools by grouping them into categories and rendering the "AVAILABLE TOOLS" block based on which categories are currently unlocked.

## Look here to
- How to parse category names from the `open_tools` parameters (`requested_categories`).
- Where to find the logic for grouping tools into categories vs. loose tools (`group`).
- How to generate the full text description shown to the agent (`describe`).
- What the return structure of the `open` method is when categories are requested.

## Not here
- The definition of a tool's category: this relies on `self.registry.category_of(tool_name)`.
- The actual tool descriptions: these are retrieved via `self.registry.get_tool_info(name)`.
- The definition of the tool registry itself: this is passed into `__init__` as `registry`.

## How it works
### Generating Tool Descriptions (`describe`)
1. `describe` calls `self.group(tool_names)` to separate tools into `categories` (grouped by category name) and `loose` (tools with no assigned category).
2. It determines which categories are `opened` (present in `open_categories`) and which are `closed`.
3. If no categories exist, it returns only the descriptions for `loose` tools.
4. If categories exist, it constructs the output:
    a. Lists closed categories and their descriptions (if available via `category.description`).
    b. Appends a header indicating if all categories are open or if there are categories.
    c. Appends the `OPEN_TOOLS_DOC`.
    d. Appends descriptions for `loose` tools.
    e. For each `opened` category, it adds a header (`# category: {name}`), extends the output with descriptions for all tools in that category, and appends any extra description provided by `category.describe_open()`.

### Processing Category Requests (`open`)
1. `open` first calls `self.group(tool_names)` to see what categories are available.
2. It calls `requested_categories(params)` to parse the requested category names from the input parameters.
3. It iterates through `requested` names, classifying them as `unknown`, `already` open, or `opened` (newly opened).
4. It updates the `open_categories` list in place if categories are newly opened.
5. It constructs and returns a result dictionary detailing the status (`SUCCESS`/`FAILED`) and listing which categories were opened, already open, or unknown.

## Changing it
### Modifying how category names are parsed from parameters
1. Modify the logic within `requested_categories` to handle new input formats for category names.
2. Ensure the parsing logic correctly handles the replacement of semicolons with commas (`.replace(";", ",")`).

### Changing the structure of the rendered tool description
1. Modify the `describe` method to alter how closed categories are presented (e.g., changing the header text).
2. Adjust the logic in `describe` to change how the `OPEN_TOOLS_DOC` is included or formatted.

## Contracts & pitfalls
- The `registry` object passed to `__init__` must implement `category_of(tool_name)` (which must be callable) and `get_tool_info(name)` and `get_category(name)`.
- The `category` object returned by `self.registry.get_category(name)` must support `getattr(category, 'description', '')` and potentially `describe_open()`.
- The `open` method modifies the `open_categories` list passed to it in place.
- The `requested_categories` function expects category names to be lowercased and stripped of quotes/whitespace.

## Configuration
No configuration.
