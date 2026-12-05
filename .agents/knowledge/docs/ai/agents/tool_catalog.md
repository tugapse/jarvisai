# ToolCatalog (`src/ai/agents/tool_catalog.py`)

This file manages how an agent perceives its available tools by grouping them into categories and generating the descriptive text for the agent's prompt.

## Look here to
- How to parse category names from the `open_tools` parameter dictionary.
- Where to find the logic for grouping tools into categories versus those without a category.
- How to generate the full "AVAILABLE TOOLS" block text, distinguishing between closed and open categories.
- What the return structure of the `open` method looks like when categories are successfully opened or when errors occur.

## Not here
- The definition of a tool's category mapping: this relies on `self.registry.category_of(tool_name)`.
- The specific tool description content: this is retrieved via `self.registry.get_tool_info(name)` and `self.registry.get_category(name)`.
- The definition of the tool registry itself: this is passed into `ToolCatalog.__init__` as `registry`.

## How it works
### Generating Tool Grouping
1. `ToolCatalog.group` iterates over `tool_names` provided.
2. For each name, it calls `self._category_of(name)` to determine its category using the `registry`.
3. If a category is found, the tool name is added to the corresponding category dictionary; otherwise, it is added to the `loose` list.
4. Returns the dictionary of categories and the list of loose tools.

### Generating Tool Description (`describe`)
1. `describe` first calls `self.group(tool_names)` to separate tools into categories and loose tools.
2. It determines which categories are `opened` based on `open_categories` and which are `closed`.
3. If no categories exist, it returns only the descriptions of the loose tools.
4. If categories exist, it constructs the output string:
    a. Appends a header indicating if categories are closed or all open.
    b. Appends the `OPEN_TOOLS_DOC` constant.
    c. Appends descriptions for all loose tools.
    d. For each opened category, it adds a header, appends the full descriptions of its tools, and appends any extra description provided by the category object via `category.describe_open()`.

### Executing `open_tools` (`open`)
1. `open` first calls `self.group(tool_names)` to see what categories are available.
2. It calls `requested_categories(params)` to parse the requested category names from the input parameters.
3. It iterates through the `requested` names, updating the `open_categories` list in place, and tracking which categories were `opened`, `already` open, or `unknown`.
4. It returns a result dictionary indicating `SUCCESS` or `FAILED`, detailing which categories were opened, already open, or if any unknown categories were requested.

## Changing it
### Modifying how category names are parsed from parameters
1. Modify the logic inside `requested_categories` to handle new input formats (e.g., JSON objects instead of strings/lists).
2. Ensure the new parsing logic correctly handles iteration over values derived from `params.get(key)` for keys "category", "categories", or "name".

### Changing the structure of the tool description output
1. Modify the logic within `ToolCatalog.describe` to alter how closed categories are presented (e.g., change the header text or the format of the category name/description line).
2. If changing the structure of the "OPEN TOOLS" section, ensure the logic correctly handles the inclusion of `extra` descriptions from `category.describe_open()`.

## Contracts & pitfalls
- `ToolCatalog.__init__` requires a `registry` object that must implement `category_of`, `get_tool_info`, and `get_category`.
- `self.registry.get_category(name)` must return an object that either has a `description` attribute or is `None`.
- The `open` method modifies the `open_categories` list passed to it in place.
- The `open_tools` mechanism relies on the pipeline allowing the call to proceed even if the category is not yet open; the permission gate is external.

## Configuration
No configuration.
