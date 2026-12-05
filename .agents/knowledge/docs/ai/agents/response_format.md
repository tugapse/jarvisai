# Agent Response Format (`src/ai/agents/response_format.py`)

Resolves output format choices (`xml` vs `plain`) for agents and maps formats to their corresponding parser instances, prompt rule files, and error reminder messages.

## Look here to
- change how response format resolution prioritizes agent, pipeline, and global configuration
- add a new output format or register a new response parser
- update output format rule filenames or model failure reminder text
- check whether a system prompt text forces XML formatting

## Not here
- parsing plain text stream tokens: handled by [PlainAgentParser](/ai/agents/response_parser.md)
- parsing XML response blocks: handled by [ResponseParser](/ai/agents/xml_response_parser.md)
- loading program settings: handled by [ProgramConfig](/ai/config.md)

## How it works
### Resolving output format
1. `resolve` checks `agent_config["response_format"]`, `pipeline_config["response_format"]`, and the passed `setting` in priority order.
2. `normalize` converts values to lowercased strings and validates them against `FORMATS`.
3. If an invalid format is passed to `normalize`, it invokes `func.error` via [func](/ai/functions.md) and returns `None`.
4. `resolve` returns the first valid format found, or falls back to `DEFAULT_FORMAT` (`plain`).

### Instantiating response parsers
1. `make_parser` accepts a format string (`xml` or `plain`).
2. If `fmt` is `plain`, it dynamically imports and returns a [PlainAgentParser](/ai/agents/response_parser.md).
3. Otherwise, it dynamically imports and returns a [ResponseParser](/ai/agents/xml_response_parser.md).

## Changing it
### Adding a new output format
1. Define the format constant and add it to `FORMATS` in `src/ai/agents/response_format.py`.
2. Add entries to `RULES_FILES` and `FORMAT_REMINDERS` for the new format string.
3. Update `make_parser` to return the new format's parser class.
4. Implement the parser class in its own module following the interface used by [PlainAgentParser](/ai/agents/response_parser.md).

## Contracts & pitfalls
- Resolution priority in `resolve` is strict: `agent_config` > `pipeline_config` > `setting` > `DEFAULT_FORMAT`.
- `setting_value` suppresses all exceptions when loading [ProgramConfig](/ai/config.md) fails (such as in unconfigured test environments) and returns `None`.
- `looks_xml_only` performs substring matching on prompt text to identify hardcoded XML requirements that would conflict with `plain` formatting rules.

## Configuration
- `AGENT_RESPONSE_FORMAT`: Setting key retrieved via [ProgramConfig](/ai/config.md) that sets the global default response format (`xml` or `plain`).
