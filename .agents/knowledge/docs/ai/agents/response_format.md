# Response Format Control (`src/ai/agents/response_format.py`)

This file determines which output format (`xml` or `plain`) an agent uses, manages the selection logic based on configuration precedence, and provides factory methods for the corresponding parsers.

## Look here to
- How to change the default response format if no configuration is set.
- Where to find the specific parser implementation for `xml` vs `plain` output.
- How to override the response format using agent-specific or pipeline-specific settings.
- What the fallback behavior is when an unknown response format string is provided.
- How to check if a prompt text strongly suggests an XML output format.

## Not here
- The specific parsing logic for `plain` output: handled by [ai/agents/response_parser.md](/ai/agents/response_parser.md).
- The specific parsing logic for `xml` output: handled by [ai/agents/xml_response_parser.md](/ai/agents/xml_response_parser.md).
- The definition of the `AGENT_RESPONSE_FORMAT` setting: defined in [ai/config.md](/ai/config.md).
- The error handling mechanism for unknown formats: uses `ai.functions.error`.

## How it works
### Resolving the Agent Response Format
1. The `resolve` function iterates through configuration sources in order: agent-specific `response_format`, pipeline-specific `response_format`, and finally the global `setting`.
2. For each source, `normalize` is called to validate and convert the value to `"xml"` or `"plain"`.
3. If `normalize` returns a valid format string, that string is immediately returned.
4. If all sources fail to provide a valid format, `DEFAULT_FORMAT` (`"plain"`) is returned.

### Creating the Response Parser
1. The `make_parser` function accepts a format string (`fmt`).
2. If `fmt` is `"plain"`, it instantiates and returns `PlainAgentParser` from `ai.agents.response_parser`.
3. Otherwise (implying `"xml"`), it instantiates and returns `ResponseParser` from `ai.agents.xml_response_parser`.

## Changing it
### Changing the Default Format
1. Modify the `DEFAULT_FORMAT` constant at the top of the file to `"xml"` if plain is no longer the desired default.

### Adding a New Response Format (e.g., JSON)
1. Add the new format string (e.g., `"json"`) to `FORMATS`.
2. Update `RULES_FILES` to map the new format to its corresponding rule file.
3. Update `FORMAT_REMINDERS` with the specific reminder text for the new format.
4. Implement a new parser class (e.g., `JsonAgentParser`) and update `make_parser` to instantiate it when the new format is detected.

## Contracts & pitfalls
- The `resolve` function strictly follows the precedence: Agent > Pipeline > Global Setting.
- `normalize` will call `func.error` if an unknown format string is encountered, halting execution flow unless caught externally.
- The parsers returned by `make_parser` are expected to return a dictionary containing specific keys: `status`, `thought`, `notes`, `manifest`, `action`, and `response_to_user`.
- `looks_xml_only` relies on the presence of specific substrings (`<response>`, "MANDATORY XML FORMAT", "XML Schema") in the prompt text to determine XML intent.

## Configuration
AGENT_RESPONSE_FORMAT: Controls the global default response format for agents. Reads from `ai.config.ProgramConfig.get_current().get(ai.config.ProgramSetting.AGENT_RESPONSE_FORMAT)`. Default is `PLAIN`.
