# Payload Limits (`src/ai/agents/payload_limits.py`)

This file enforces size constraints on data passed into agent payloads, truncating large tool results to prevent context overflow while preserving instructions on how to retrieve the full data.

## Look here to
- How to cap a tool result when it exceeds the context limit for small models?
- What is the default character limit for a tool result payload?
- How to handle truncation when the result contains file contents?
- Where is the logic for generating the "Next part" instruction for truncated files?

## Not here
- The full content of the result when it is small enough (the original result is returned).
- The definition of the Sentinel or long-term memory storage mechanism.

## How it works
### Capping a general result
1. `cap_tool_result` receives the `result` and `max_chars`.
2. It attempts to serialize `result` to `text` using `json.dumps` or falls back to `str(result)`.
3. If `len(text)` is less than or equal to `max_chars`, the original `result` is returned immediately.
4. If the result is not a dictionary containing `"files"`, a truncated dictionary is constructed containing `"truncated": True`, a `"preview"` (the first `max_chars` of the text), and a generic `"note"`.

### Capping results with file contents
1. `cap_tool_result` checks if `result` is a dictionary containing `"files"`.
2. It calculates a `budget` per file, which is at least 500 or `max_chars / len(files)`.
3. For each file content exceeding the `budget`, `_truncate_text` is called.
4. `_truncate_text` splits the text into lines, truncates based on `budget`, and constructs a specific `note` detailing the line range for the next part.
5. The function returns a new dictionary containing the original structure but with the `"files"` dictionary updated with the truncated content and `"truncated": True`.

## Changing it
### Adjusting the default character limit
1. Modify the value of `DEFAULT_TOOL_RESULT_MAX_CHARS` in `src/ai/agents/payload_limits.py`.
2. If the change affects how file budgets are calculated, verify the logic in `cap_tool_result` which uses `max_chars // len(files)`.

### Modifying file truncation behavior
1. Change the logic within `_truncate_text` to alter how `next_end` is calculated, specifically the condition: `if chunk_end - next_end <= len(kept) // 4:`.
2. Ensure that any change to line-based truncation is documented, as the resulting `note` relies on line numbers.

## Contracts & pitfalls
- The `_truncate_text` function assumes that if `file_total` is 0, the total line count is derived from the line indices present in the input text structure.
- When truncating files, the budget calculation in `cap_tool_result` uses `max(500, max_chars // len(files))`, meaning the per-file budget is never less than 500 characters.
- The generated note for truncated files relies on the caller respecting the instruction: "Do not read from line 1 again."
- If `result` is a dictionary but lacks `"files"`, it is treated as a generic payload and truncated using the simple text preview method.

## Configuration
No configuration.
