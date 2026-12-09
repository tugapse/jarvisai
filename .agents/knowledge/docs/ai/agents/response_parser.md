# ResponseParser (`src/ai/agents/response_parser.py`)

This file provides classes for parsing structured output from AI models using proprietary plain text protocols, specifically handling tokens like `____@thought`, `____@tool:`, and `____@manifest`.

## Look here to
- How to modify the regex used to identify proprietary tokens like `____@`
- How to correct YAML formatting errors (like unquoted variables or indentation drift) within tool arguments
- How to change the logic for determining if a model response constitutes a successful action or a failure requiring re-prompting
- Where to find the logic for extracting the tool name and parameters from a tool block
- How to adjust the parsing of the `____@manifest` key-value pairs

## Not here
- The definition of the `ai.functions` module or its logging capabilities ([ai/functions.md](/ai/functions.md)).
- The general structure of the agent orchestrator that consumes the parsed output.
- The definition of the `__init__.py` module structure ([__init__.md](/__init__.md)).

## How it works
### Parsing a raw string response (ResponseParser.parse)
1. The `parse` method splits the `raw_string` using `self.token_pattern` (regex matching `____@` tokens) into segments.
2. It iterates over the segments, mapping each token (e.g., `____@thought`) to its subsequent content.
3. It extracts standard fields (`thought`, `notes`, `response_to_user`, `agent_target`).
4. It calls `_parse_key_value_block` on the `____@manifest` content to create a dictionary.
5. It searches for any token starting with `____@tool:` to identify a tool call.
6. If a tool token is found, it calls `_parse_tool_block` to extract the tool name, intent, and parameters.
7. It returns a standardized dictionary containing `status`, `thought`, `manifest`, and the `action` dictionary.
### Parsing a plain agent response (PlainAgentParser.parse)
1. The `parse` method first cleans the `raw_string` by removing `<think>...</think>` blocks and markdown fences (` ``` `).
2. It checks if any `____@` tokens exist; if not, it returns a `FAILED` status.
3. It substitutes inline tool references (`____@tool:name`) into the standard token format (`____@tool: name`).
4. It calls `super().parse(text)` to get the base structure.
5. It checks for the presence of `____@TARGET` tokens; if missing, it sets `action["agent_target"]` to an empty string.
6. It checks for `____@message` and populates `action["message_to_target"]` if found.
7. It validates that `tool_parameters` is a dictionary and that the response is not a failure due to malformed ARGS.
8. It returns the final parsed dictionary, which is `FAILED` if no tool, target, or user response is present.

## Changing it
### Modifying the token identification regex
1. Locate `self.token_pattern` in `ResponseParser.__init__`.
2. Update the regex `r"(\s*____@[A-Za-z_:]+)"` to match new proprietary token formats.
3. Ensure any new tokens are also handled in the logic within `ResponseParser.parse` if they carry structured data.
### Altering YAML sanitization rules
1. Modify `ResponseParser._sanitize_yaml` to change how unquoted variables are handled (e.g., changing the regex substitution).
2. Adjust the logic within `_sanitize_yaml` if the indentation drift correction needs to change (e.g., changing the forced indent from 2 spaces).
### Changing the failure condition for PlainAgentParser
1. In `PlainAgentParser.parse`, modify the final conditional check: `if not (action.get("tool_name") or action.get("agent_target") or parsed.get("response_to_user")):`
2. Adjust the logic to define what constitutes a successful response for the plain agent format.

## Contracts & pitfalls
- `ResponseParser` assumes that if `____@tool:` is present, the content following it contains the tool name on the first line, followed by optional `INTENT:` and `ARGS:`.
- `PlainAgentParser` relies on the base parser succeeding; if `super().parse()` returns `FAILED`, the plain parser immediately returns that failure.
- `PlainAgentParser` requires that if a tool is called, the `tool_parameters` must be a dictionary, otherwise it returns a `FAILED` status.
- The `_parse_key_value_block` assumes that keys and values are separated by the first colon (`:`) encountered on a line.

## Configuration
No configuration.
