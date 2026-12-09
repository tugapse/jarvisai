# Tool Preview Generation (`src/ai/agents/tool_preview.py`)

This file generates human-readable, often colorized, previews of tool calls that require human-in-the-loop (HIL) approval for various actions like file writing, command execution, or patching.

## Look here to
- How to generate the preview lines for an `execute_command` tool call.
- What the subject line looks like when previewing a `write_file` action.
- How to generate the diff preview for a `patch_file` request.
- Where to find the logic for determining the terminal width for command wrapping.
- How to check if a tool call is covered by an "always" scope using `always_scope`.

## Not here
- The definition of the specific tools being previewed (e.g., `execute_command`, `write_file`).
- The logic for determining if a file exists before a write operation (uses `os.path.exists`).
- The full implementation of the `describe` or `rule_for` functions ([ai/agents/approval_scope.md](/ai/agents/approval_scope.md)).
- The definition of `ALWAYS_GATED` ([ai/tools/mcp/admin.md](/ai/tools/mcp/admin.md)).

## How it works
### Generating Command Line Previews
1. `command_lines` calls `_split_chain` to break the input `command` string into top-level parts based on `&&` or `||`.
2. Each part is wrapped using `textwrap.wrap` based on the calculated terminal width (`_width()`).
3. The resulting wrapped lines are formatted and returned.

### Generating File Write Previews
1. `request_summary` checks if `tool == "write_file"`.
2. It checks `os.path.exists` for the target path.
3. It constructs the subject line indicating if the file is 'overwrite' or 'new file'.
4. It calls `_block` to format the content preview using the `GREEN` color.

### Generating Patch File Previews
1. `request_summary` checks if `tool == "patch_file"`.
2. It calls `diff_lines` using the provided `search` and `replace` strings.
3. `diff_lines` uses `difflib.SequenceMatcher` to find opcodes, formatting additions (`+` in `GREEN`) and deletions (`-` in `RED`).

### Generating Generic Tool Previews
1. If the tool is not recognized, `request_summary` iterates over `params.items()`.
2. It formats the first 6 key/value pairs, clipping long values, and appends a count if there are more items.

### Finalizing the Description
1. `describe_tool_request` calls `request_summary` to get the subject and body lines.
2. It calls `always_scope` to determine if a broader scope applies.
3. It combines the tool name, subject, body, and the scope information into the final list of lines.

## Changing it
### Adjusting the maximum number of preview lines
1. Modify the constant `MAX_PREVIEW_LINES` at the top of the file.
2. If changing this affects how many lines are shown, ensure `_block` logic remains consistent with the new limit.

### Changing how command lines are wrapped
1. Modify the `_width` function to change the default terminal size used in `shutil.get_terminal_size`.
2. Adjust the width calculation in `command_lines` if the fixed offset (`- 6`) needs modification.

### Modifying the logic for file existence check
1. Change the path resolution logic within `request_summary` for `write_file` to use a different path resolution mechanism instead of `os.path.exists`.

## Contracts & pitfalls
- The `_target` function relies on the presence of `path`, `filepath`, or `location` keys in the parameters dictionary; otherwise, it defaults to "@ROOT".
- `diff_lines` assumes that `search` and `replace` are strings or can be converted to strings; if they are complex objects, the output may be unexpected.
- The `_split_chain` function is designed to parse shell operators (`&&`, `||`) only at the top level and may fail if complex quoting rules are violated.
- The `_width` function has a fallback to 100 if terminal size detection fails, which might result in overly wide previews on small terminals.

## Configuration
No configuration.
