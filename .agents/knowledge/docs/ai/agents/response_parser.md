# ResponseParser (`src/ai/agents/response_parser.py`)

This file is responsible for parsing unstructured text responses from AI models into structured Python dictionaries, specifically handling proprietary tokens like `____@` to extract thought, manifest data, user responses, and tool calls.

## Look here to
- How to modify the regex used to identify proprietary tokens (`____@`)
- How to correct YAML formatting errors (e.g., unquoted variables, indentation drift) within tool arguments
- How to alter the logic that determines if a tool call is present or valid in the response
- How to change the structure of the final returned dictionary from the main `parse` method
- How to adjust the logic for handling `____@TARGET` when using the `PlainAgentParser`
- Where to find the logic that converts `priority` to `current_priority` in the manifest

## Not here
- The definition of the core functions available to the agent: See [ai/functions.md](/ai/functions.md).
- The general initialization structure of the AI framework: See [__init__.md](/__init__.md).
- The high-level structure of the `ai` package: See [ai/__init__.md](/ai/__init__.md).

## How it works
### Parsing standard tokens (ResponseParser.parse)
1. The `parse` method splits the `raw_string` using `self.token_pattern` (regex matching `____@` tokens).
2. It iterates over the resulting segments to map tokens to their content in `data_map`.
3. It extracts standard fields: `thought`, `notes`, `response_to_user`, and `agent_target` from `data_map`.
4. It calls `_parse_key_value_block` on the content associated with `____@manifest` to create the `manifest` dictionary.
5. It searches `data_map` for any key starting with `____@tool:`.
6. If a tool token is found, it calls `_parse_tool_block` to extract `tool_name`, `tool_parameters`, and `intent`.
7. Finally, it returns a standardized dictionary containing `status`, `thought`, `notes`, `manifest`, `action`, and `response_to_user`.

### Parsing plain agent format (PlainAgentParser.parse)
1. The `parse` method first cleans the `raw_string` by removing `<think>...</think>` blocks and markdown fences (` ``` `).
2. It checks if any `____@` tokens exist; if not, it returns a FAILED status.
3. It substitutes inline tool calls (`____@tool:name`) into the standard token format (`____@tool: name`).
4. It calls `super().parse(text)` to get the base structured data.
5. It converts the manifest keys to lowercase and specifically maps `priority` to `current_priority`.
6. It checks for the presence of `____@TARGET` tokens; if missing, it sets `action["agent_target"]` to `""`.
7. It calls `_token_text` to extract content from `____@message` and sets `action["message_to_target"]` if found.
8. It performs validation checks on `tool_parameters` and ensures at least one actionable element (tool, target, or response) exists before returning the final parsed dictionary.

## Changing it
### Modifying YAML sanitization rules
1. Locate `_sanitize_yaml` in `ResponseParser`.
2. Adjust the regex substitution `re.sub(r':\s*(@[A-Za-z0-9_/.-]+)', r': "\1"', yaml_str)` if the pattern for unquoted variables needs to change.
3. Modify the indentation logic within the loop to enforce different spacing or handling for multi-line blocks.

### Changing the structure of the final output
1. Modify the return statement within `ResponseParser.parse`.
2. Update the keys or values being placed into the final dictionary returned upon success.
3. If changing the structure, ensure the `PlainAgentParser` logic correctly maps the new structure or handles the differences between the base and plain parsers.

## Contracts & pitfalls
- The base parser relies heavily on the strict ordering and presence of `____@` tokens to correctly segment the response.
- `_parse_tool_block` assumes the tool name is the very first non-empty line of the tool content block.
- `PlainAgentParser` assumes that if `____@TARGET` is missing, the orchestrator should proceed without a target, setting `agent_target` to `""`.
- The `_sanitize_yaml` function aggressively strips leading whitespace from all lines in the YAML block, which might alter intended structure if the model relies on specific indentation outside of code blocks.
- The `PlainAgentParser` validation requires that if a tool call is present, `tool_parameters` must be a dictionary, otherwise it fails.

## Configuration
No configuration.
