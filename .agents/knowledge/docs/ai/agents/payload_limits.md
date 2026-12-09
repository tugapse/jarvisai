# Payload Limits (`src/ai/agents/payload_limits.py`)

This file enforces character limits on data passed into agent payloads, truncating large tool results to prevent context overflow while preserving mechanisms to retrieve the full data later.

## Look here to
- How to limit the size of a single tool result before it enters the agent context?
- What is the difference between `DEFAULT_TOOL_RESULT_MAX_CHARS` and `HEAVY_RESULT_CHARS`?
- How to handle truncation when the result contains file content within a dictionary structure?
- Where is the logic to generate the instruction for retrieving the rest of a truncated result?

## Not here
- The full content of the result is maintained by memory for the Sentinel/long-term memory, which is managed elsewhere.
- The process of distilling heavy results into a fact sheet is handled by the Sentinel or `/compact`.

## How it works
### Capping a Tool Result
1. The `cap_tool_result` function receives a `result` and an optional `max_chars`.
2. It first attempts to serialize the `result` to a JSON string (`text`). If serialization fails, it falls back to `str(result)`.
3. If `len(text)` is less than or equal to `max_chars`, the original `result` is returned immediately.
4. If the result is a dictionary containing a `"files"` key (and that key contains content), the function iterates over these files.
5. For each file content string exceeding a calculated `budget`, it calls `_truncate_text`.
6. `_truncate_text` splits the text into lines, truncates lines based on the `budget`, and constructs a specific `note` indicating the line range for the next part.
7. If the result is not structured with files, it is converted into a dictionary containing `"truncated": True`, a `"preview"` (the first `max_chars`), and a generic `"note"` instructing the user on retrieval methods.

## Changing it
### Adjusting the default character limit for tool results
1. Modify the `DEFAULT_TOOL_RESULT_MAX_CHARS` constant at the top of the file.
2. If the change affects how file content is handled, review the logic within `cap_tool_result` where `budget` is calculated based on `max_chars`.

### Changing the truncation behavior for file contents
1. Modify the `budget` calculation inside `cap_tool_result` when processing file contents: `budget = max(500, max_chars // len(files))`.
2. If the line-based truncation logic needs adjustment, modify `_truncate_text`.

## Contracts & pitfalls
- If `max_chars` is zero or negative, the original `result` is returned unmodified.
- When truncating file content via `_truncate_text`, the generated `note` strictly dictates the next read range (`start_line` and `end_line`) for subsequent retrieval calls.
- The fallback for calculating `file_total` in `_truncate_text` defaults to 0 if line ranges are not fully specified.
- The generic truncation note assumes the user can use `grep_file` or `read_file` with line ranges.

## Configuration
No configuration.
