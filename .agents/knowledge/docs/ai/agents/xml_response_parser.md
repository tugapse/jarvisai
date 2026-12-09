# ResponseParser (`ai/agents/xml_response_parser.py`)

This file is responsible for parsing raw string outputs from an AI agent, interpreting whether the content is structured as XML or JSON, and extracting structured data like tool calls, thought processes, and user responses.

## Look here to
- How to force the parser to treat the input as JSON instead of XML.
- Where to modify the logic for handling malformed XML structures during parsing.
- How to change which fields are considered essential for a successful agent instruction.
- How to adjust the rules for trimming content when parsing tool parameters (e.g., for code blocks).
- Where to find the logic that attempts to recover a response when boundaries are missing.

## Not here
- The definition of the core functions used by the parser, such as `func.debug` or `func.log` ([ai/functions.md](/ai/functions.md)).
- The overall structure of the agent pipeline that calls this parser.

## How it works
### Strict XML Parsing Flow
1. The `parse` method first attempts to find a complete `<response>...</response>` block in the input string.
2. If boundaries are found, `_parse_xml_block` is called after running `_preprocess_xml` to clean common LLM formatting errors.
3. If `ET.fromstring` succeeds, the data is extracted using `get_text` and returned as a success dictionary.
4. If `ET.fromstring` fails, the code attempts multiple sanitization steps (`_sanitize_block`, `_sanitize_tool_params`) before retrying parsing.

### Recovery Flow (Field Extraction)
1. If strict parsing fails, the `parse` method proceeds to recovery.
2. `_extract_fields` uses regex to pull out known fields (`thought`, `notes`, `manifest`, `action`, etc.) from the raw text, using masking to ignore content inside CDATA blocks.
3. `_candidate_block` attempts to wrap the extracted content into a `<response>` tag.
4. If re-wrapping succeeds, `_parse_xml_block` is called on the rewrapped block, and the results are merged with the regex extractions via `_merge`.
5. If re-wrapping fails, the regex-extracted fields are used directly.
6. The final result is checked by `_has_instruction` to determine if the output is actionable; if not, a failure status is returned.

## Changing it
### Changing the default parsing mode
1. Instantiate `ResponseParser` by passing `"json"` to the `parameter_mode` argument in the constructor.
2. This changes the behavior of `_extract_params` and `_extract_params_text` to expect and parse JSON instead of XML children.

### Modifying field extraction logic
1. Update the `TOP_LEVEL_TAGS`, `FREE_TEXT_TAGS`, or `ACTION_FIELDS` class attributes to include or exclude specific tags.
2. If adding a new field, ensure the corresponding regex patterns in `_extract_fields` and `_find_tag` are robust enough to handle the new tag structure.

## Contracts & pitfalls
- The parser relies heavily on the input being either well-formed XML or containing recognizable tags/structures that the regex recovery methods can find.
- `_trim_block` behavior is critical: if `keep_indent=False` (for inline values), leading/trailing whitespace is fully stripped, which is necessary for paths/numbers but breaks code block fidelity.
- The recovery mechanism (`_merge`) prioritizes the strict XML parse result, falling back to regex extraction only if the XML parse fails.
- The `_has_instruction` method defines success; if the output contains no non-null tool name, agent target, or user reply, it is marked as a failure, regardless of other content.

## Configuration
No configuration.
