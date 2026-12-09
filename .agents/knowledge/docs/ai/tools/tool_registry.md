# ToolRegistry (`src/ai/tools/tool_registry.py`)

This file manages the centralized registration, retrieval, and execution of all callable tools available to the AI agent, enforcing a Singleton pattern for global access.

## Look here to
- How do I register a function globally without it being part of a category?
- How do I ensure a tool category is registered correctly, especially if names clash?
- Where is the logic to convert LLM-generated text into a structured tool call?
- How can I execute a registered tool given a name and parameters?
- What is the difference between the singleton instance and the `isolated()` registry?

## Not here
- The definition of a `ToolCategory` object: see [ai/tools/category.md](/ai/tools/category.md).
- The specific logic for tool execution failure handling: see [ai/functions.md](/ai/functions.md).
- The implementation of the `ResponseParser`: see [ai/agents/response_parser.md](/ai/agents/response_parser.md).

## How it works
### Singleton Instantiation
1. The first call to `ToolRegistry()` initializes the single instance, setting up `_tools`, `_categories`, and `_tool_category` dictionaries.
2. Subsequent calls return the existing instance.
3. `isolated()` creates a new, independent registry instance for use across multiple concurrent agent runs.

### Registering a Tool
1. `register_tool(name, func_ref)` adds the callable directly to `self._tools` and makes it globally available.

### Registering a Category
1. `register_category(category)` first validates the category using `validate_category` from [ai/tools/category.md](/ai/tools/category.md).
2. It checks for name conflicts using `_same_category_class` to prevent overwriting categories with different underlying classes.
3. It iterates through the category's tools, checking for existing owners in `_tool_category`.
4. If a tool belongs to another category, it is logged as a clash and removed from the current category's list.
5. The category is stored in `self._categories`, and the valid tools are added to `self._tools` and `self._tool_category`.

### Executing a Tool
1. `execute_tool(name, params)` checks if `name` exists in `self._tools`.
2. If found, it calls `_coerce_params(name, p)` to attempt type conversion based on the tool's docstring schema.
3. The function is called using `self._tools[name](**p)`.
4. Errors during execution are caught and returned as a failure status.

### Parsing LLM Tool Calls
1. `parse_manual_tags(text)` first checks for the YAML format trigger (`____@tool_end`) and uses [ai/agents/response_parser.md](/ai/agents/response_parser.md) if found.
2. If not YAML, it uses a regex pattern to find J.A.R.V.I.S. or Gemma tags (`____@tool`, etc.).
3. It then manually parses the arguments block, handling nested quotes and brace counting to extract `raw_args`.
4. The raw arguments are cleaned (Gemma artifacts removed) and passed to `yaml.safe_load` to produce the final structured dictionary.

## Changing it
### Modifying Tool Parameter Coercion
1. Update the logic within `_coerce_params` to handle new types (e.g., `float`) or change the regex matching for existing types.
2. Ensure that any new type requires corresponding updates in the docstring format expected by `parse_docstring_to_schema`.

### Changing Tool Call Parsing Logic
1. Modify the regex pattern in `parse_manual_tags` if a new proprietary tag format needs to be supported.
2. Adjust the state machine logic within `parse_manual_tags` if the structure of the argument block changes (e.g., different delimiters).
3. If changing the YAML parsing behavior, ensure `yaml.safe_load` is still appropriate for the expected input structure.

## Contracts & pitfalls
- The Singleton pattern must be respected; use `isolated()` when concurrent, independent agent runs are required.
- `register_category` strictly enforces that a tool name cannot belong to two different categories simultaneously; clashes result in warnings or errors.
- `_coerce_params` relies entirely on the docstring's `Args:` section to infer types (`integer`, `boolean`); if the docstring is missing or malformed, coercion fails, and inputs remain strings.
- `parse_manual_tags` relies on specific delimiters (`____@tool_end`, `____@tool`) being present in the LLM output stream.
- `get_tool_info` relies on `inspect.cleandoc` correctly stripping leading whitespace from the docstring.

## Configuration
No configuration.
