# ResponseParser (`src/ai/agents/xml_response_parser.py`)

This file is responsible for parsing raw string outputs from an AI agent, determining if the output contains structured data (XML or JSON) representing a thought process, a tool action, or a user response.

## Look here to
- How do I ensure the parser correctly handles malformed XML by applying block sanitization?
- Where can I change the default parsing mode from "xml" to "json"?
- How should I modify the logic to detect a valid instruction (tool call, target, or user reply)?
- What are the specific tags that constitute a complete response structure?
- How can I adjust the logic for trimming parameter values based on whether they are inline or blocks?

## Not here
- The definition of the core functions like `func.debug` or `func.log` ([ai/functions.md]).
- The overall structure of the agent execution loop ([__init__.md]).
- The definition of the `manifest` structure itself, only how it is extracted ([ai/agents/xml_response_parser.md]).

## How it works
### Strict XML Parsing Flow
1. The `parse` method first attempts to find a complete `<response>...</response>` block in the input string.
2. If boundaries are found, `_parse_xml_block` is called.
3. `_parse_xml_block` first runs `_preprocess_xml` to clean common LLM formatting errors (e.g., non-breaking spaces, extra whitespace in tags).
4. It attempts `ET.fromstring`. If this fails, it attempts aggressive salvage by running `_sanitize_block` on `thought`, `notes`, and `response_to_user`, followed by `_sanitize_tool_params`.
5. If parsing succeeds, it extracts fields using `get_text` and returns a SUCCESS status.
6. If parsing fails even after salvage, the recovery flow is initiated.

### Recovery Flow (Regex Extraction)
1. If strict parsing fails, `_extract_fields` runs to pull known fields using regex, tolerating broken structure.
2. `_candidate_block` attempts to wrap the entire text into a `<response>` block based on the presence of top-level tags.
3. If a candidate block is formed, `_parse_xml_block` is called on it, and the results are merged with the regex extractions using `_merge`.
4. If no rewrapped block is found, the results from `_extract_fields` are used directly.
5. The final result is checked by `_has_instruction` to determine if the output is actionable; if so, it is returned with `recovered: True`.

## Changing it
### Altering Parameter Value Trimming Logic
1. Modify the `CODE_PARAMS` tuple within `ResponseParser` to include or exclude tags whose values should be fully stripped versus those that retain indentation.
2. Adjust the logic inside `_trim_block` if the definition of "inline value" vs. "block" needs to change.

### Modifying Field Extraction Tolerance
1. To change which tags are considered free text, update `FREE_TEXT_TAGS`.
2. To change which fields are looked for in the action block, update `ACTION_FIELDS`.
3. To alter the fallback behavior when a tag is missing, modify the logic within `_extract_fields` or `_merge`.

## Contracts & pitfalls
- The parser relies heavily on the structure of `<response>...</response>` for its primary success path.
- If the AI output contains complex nested XML that is not correctly wrapped in CDATA or escaped, the aggressive sanitization in `_parse_xml_block` might fail or corrupt data.
- `_extract_fields` uses regex and relies on the `_clean_value` helper to correctly unescape HTML entities; failures here lead to incorrect data.
- The `_merge` function assumes that if a field is empty in the primary (XML) parse, the fallback (Regex) parse will contain the correct value.
- `_has_instruction` defines the contract for a "successful" output; changing this logic alters what the agent considers a valid next step.

## Configuration
No configuration.
