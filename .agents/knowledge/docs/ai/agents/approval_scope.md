# Approval Scope Logic (`src/ai/agents/approval_scope.py`)

This file defines the logic for determining the scope of an "always" permission grant, specifically how a single approval rule applies to subsequent calls for shell commands and file operations.

## Look here to
- How to generate the specific rule string for a shell command like `git status`?
- What is the exact directory scope covered by a file tool rule?
- How to check if a given tool call is covered by a set of existing permission rules?
- Where are the predefined lists of shell and file tools (`SHELL_TOOLS`, `FILE_TOOLS`) defined?

## Not here
- The definition of the tools themselves; these are referenced by name (e.g., `execute_command`).
- The overall session management or rule storage mechanism; this file only evaluates the rules.

## How it works
### Generating a Shell Command Rule
1. Call `command_prefix(command)` to parse the input command string.
2. If the command contains shell operators (`_SHELL_OPERATORS`), `command_prefix` returns `None`.
3. If parsing succeeds, `command_prefix` returns the program name, optionally followed by a single sub-command if it matches `_SUBCOMMAND`.
4. `rule_for` uses this prefix to construct a rule string in the format `"{tool}|cmd:{prefix}"`.

### Generating a File Tool Rule
1. Call `_path(params)` to resolve the input path, handling `@ROOT` prefixes.
2. If a valid path is found, `rule_for` constructs a rule string in the format `"{tool}|dir:{directory_of_path}"`.

### Checking Rule Coverage
1. `is_allowed` first checks if the tool name itself is in the `rules` set.
2. For shell tools, it generates the command prefix and checks if the exact rule (`f"{tool}|cmd:{prefix}"`) or the program-only rule (`f"{tool}|cmd:{program}"`) exists in `rules`.
3. For file tools, it resolves the path and iterates through `rules`, checking if the folder matches the allowed directory or is within a subdirectory of the allowed directory.

## Changing it
### Modifying Shell Command Scope Logic
1. Adjust the regex in `_SHELL_OPERATORS` if different shell operators need to be excluded from rule generation.
2. Modify `_SUBCOMMAND` regex if the definition of a valid sub-command needs to change.
3. Update `command_prefix` if the logic for extracting the program/sub-command needs refinement.

### Changing File Tool Scope Granularity
1. Modify the logic inside `is_allowed` for `FILE_TOOLS` if the directory matching (exact match vs. prefix match) needs alteration.
2. Update `_path` if the path resolution logic (e.g., handling `@ROOT`) needs to change.

## Contracts & pitfalls
- Shell commands containing shell operators (`;`, `|`, `&&`, etc.) will never be remembered by `command_prefix` and will not generate a rule.
- A rule like `"tool|cmd:git status"` only covers that specific command and not `"git status --all"`.
- A file rule `"tool|dir:/abs/folder"` covers the folder itself and any subfolders within it.
- `_path` normalizes paths using `os.path.normpath` and `os.path.abspath`, ensuring consistent path representation for rule matching.

## Configuration
No configuration.
