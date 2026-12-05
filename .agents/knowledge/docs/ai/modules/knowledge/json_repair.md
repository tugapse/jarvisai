# JsonRepair (`src/ai/modules/knowledge/json_repair.py`)

This file provides a pipeline of functions designed to automatically repair JSON strings that are malformed due to errors introduced by small language models.

## Look here to
- How to apply the full sequence of JSON repair fixes to a string.
- What the specific repair logic is for unbalanced braces or brackets in JSON.
- Where to find the function that handles invalid backslash escapes within JSON strings.
- How to modify the order in which the different JSON repair fixers are applied.
- How to check if a repaired string is valid JSON after applying the fixes.

## Not here
- The definition of the specific JSON structure being repaired (it operates on raw text).
- The implementation details of the `json.loads` function itself.

## How it works
### Repairing text using all default fixers
1. `repair_text(text, fixers)` iterates through all defined fixers in the order specified in `FIXERS` dictionary keys (comments, endquote, quotes, escapes, brackets, flatten, commas).
2. Each fixer function (`FIXERS[name](text)`) transforms the input text sequentially.
3. `parse_error(text)` is called on the final text to determine if it is valid JSON.
4. `repair_text` returns the transformed text and the error message (or `None` if valid).
5. `repair(text)` calls `repair_text` using all default fixers; it returns the text only if `parse_error` returns `None`.

### Fixing unbalanced brackets
1. `fix_brackets(text)` iterates through the text character by character, maintaining a stack of open brackets (`{`, `[`).
2. If a closing bracket is encountered, it checks the stack for a match.
3. If a mismatch occurs, `_scan_cost` is used to simulate the rest of the text under different assumptions (dropping the closer, replacing the closer, or closing inner blocks) to find the lowest cost resolution.
4. If the loop finishes with an open stack, it appends the necessary closing brackets to the end of the text.

### Fixing missing commas
1. `fix_commas(text)` tokenizes the input text using `_tokens(text)`.
2. It maintains a state stack (`stack`) tracking whether the parser is inside an object or array and what state it is in (e.g., "key", "value", "after").
3. When a token indicating the end of a value is processed, it checks if the next token starts a new value and if a comma is missing between them; if so, it inserts a comma.

## Changing it
### Changing the order of JSON repair fixers
1. Modify the order of keys within the `FIXERS` dictionary definition.
2. If a new fixer is added, ensure it is placed logically relative to existing fixers (e.g., `fix_escapes` should likely run before `fix_quotes`).

### Modifying the bracket balancing logic
1. Adjust the logic within `fix_brackets` when handling a closing bracket that does not match the stack top.
2. Modify the tie-breaking logic within `fix_brackets` by altering the candidate list passed to `min()` to prioritize different repair strategies.

## Contracts & pitfalls
- Fixers are applied sequentially; the output of one fixer is the input to the next.
- `fix_brackets` relies on `_scan_cost` to accurately simulate parsing, which skips brackets inside quotes.
- `fix_commas` relies on `_tokens` correctly identifying string boundaries and punctuation.
- `repair` returns `None` if *any* fixer results in text that still fails `json.loads`.
- `fix_brackets` handles unterminated strings by leaving the rest of the text untouched, which may result in an invalid JSON structure if the truncation was the only error.

## Configuration
No configuration.
