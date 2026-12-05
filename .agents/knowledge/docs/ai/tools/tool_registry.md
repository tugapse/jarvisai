# ToolRegistry (`src/ai/tools/tool_registry.py`)

This file manages the centralized registration, retrieval, and execution of all callable tools available to the AI agent, enforcing a Singleton pattern for global access.

## Look here to
- How do I register a function that should always be available to the agent, regardless of category?
- What is the correct procedure for registering a group of tools under a specific `ToolCategory`?
- Where is the logic for coercing string inputs from the LLM into native Python types (like `int` or `bool`)?
- How can I check if a specific tool requires explicit user approval before execution?
- How is the documentation of all registered tools formatted for inclusion in the system prompt?
- How does the system parse tool calls embedded in streaming text output from the LLM?

## Not here
- The definition of a `ToolCategory` object: see [ai/tools/category.md](/ai/tools/category.md).
- The core logging and debugging utilities: see [ai/functions.md](/ai/functions.md).
- The implementation of the `ResponseParser` used for YAML tool parsing: see [ai/agents/response_parser.md](/ai/agents/response_parser.md).

## How it works
### Registering a standalone tool
1. Call `register_tool(name, func_ref)` to add a callable directly to the registry's global tool map (`self._tools`).

### Registering a tool category
1. Call `register_category(category)` after validating the category via `validate_category`.
2. The system checks for name conflicts and tool ownership conflicts using `_same_category_class` and `_tool_category`.
3. If valid, the category is stored in `self._categories`, and all tools within it are added to `self._tools` and mapped in `self._tool_category`.

### Executing a tool
1. Call `execute_tool(name, params)`.
2. The system first checks if `name` exists in `self._tools`.
3. If found, `_coerce_params` is called to attempt type conversion based on the tool's docstring schema.
4. The function is executed using `self._tools[name](**p)`.
5. Errors during execution are caught and returned in a `FAILED` status dictionary.

### Parsing streaming tool calls
1. Call `parse_manual_tags(text)` on incoming text chunks.
2. It first checks for the YAML format trigger (`____@tool_end`) and delegates parsing to `ResponseParser` ([ai/agents/response_parser.md](/ai/agents/response_parser.md)).
3. If YAML fails, it uses a regex pattern to search for J.A.R.V.I.S. or Gemma tags.
4. If a tag is found, it iteratively scans the text to find the matching closing brace `}` to extract `raw_args`.
5. `raw_args` is cleaned and passed to `yaml.safe_load` to produce the final function call dictionary.

## Changing it
### Modifying parameter type coercion logic
1. Modify the `_coerce_params` method in `src/ai/tools/tool_registry.py`.
2. Adjust the regex matching or the type checking logic (`if kind == "integer" ...`) to handle new input formats.
3. Ensure that the `parse_docstring_to_schema` method correctly generates the corresponding schema types for the new formats.

### Altering the LLM prompt format for tool descriptions
1. Modify `format_tools_for_prompt` in `src/ai/tools/tool_registry.py`.
2. Change how `schema` is constructed or how the final string is formatted to alter the presentation of tool schemas.
3. If the structure of the underlying schema changes, `parse_docstring_to_schema` might need updating to maintain consistency.

## Contracts & pitfalls
- The `ToolRegistry` must be accessed via its Singleton instance (`ToolRegistry()`) to ensure global state consistency.
- `register_category` will raise `ToolCategoryError` if a category name is reused with a different class definition, or if a tool is already owned by another category.
- `_coerce_params` relies entirely on the structure of the docstring's `Args:` section to infer types; if the docstring is malformed, coercion will fail or skip conversion.
- `parse_manual_tags` has specific fallback logic: if brace counting fails, it returns `None` to allow stream buffering, which is the expected behavior for incomplete chunks.
- The `get_tool_usage_rule` provides a strict protocol that the LLM must adhere to; any deviation from the `____@tool` / `____@tool_end` structure will result in parsing failure.

## Configuration
No configuration.
