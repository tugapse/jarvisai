# Approval Scope Logic (`src/ai/agents/approval_scope.py`)

This file defines the logic for determining the scope of an "always" permission grant, specifically how a blanket approval applies to subsequent tool calls based on command prefixes or file paths.

## Look here to
- How to check if a specific tool call is covered by existing permission rules (`is_allowed`).
- How to generate the specific string rule for an "always" approval for a command or file path (`rule_for`).
- What the specific string formats for rules are (e.g., `"tool"`, `"tool|cmd:git status"`).
- How to determine the base command prefix for shell tools (`command_prefix`).

## Not here
- The definition of which tools are considered shell or file tools (defined in `SHELL_TOOLS` and `FILE_TOOLS` constants).
- The actual execution of the tools themselves.

## How it works
### Generating a Rule for an "Always" Approval
1. Check if the `tool` is in `never_remember`. If so, return `None`.
2. If `tool` is in `SHELL_TOOLS`:
    a. Call `command_prefix` on the command parameter to get a potential prefix.
    b. If a `prefix` is found, return the formatted string `f"{tool}|cmd:{prefix}"`. Otherwise, return `None`.
3. If `tool` is in `FILE_TOOLS`:
    a. Call `_path` on the parameters to get an absolute path.
    b. If a valid `path` is found, return the formatted string `f"{tool}|dir:{os.path.dirname(path)}"`. Otherwise, return `None`.
4. For all other tools, return the `tool` name as the rule string.

### Checking if a Call is Allowed by Rules
1. Convert the input `rules` iterable into a `set`.
2. If the `tool` is directly in the `rules` set, return `True`.
3. If `tool` is in `SHELL_TOOLS`:
    a. Calculate the `prefix` using `command_prefix`. If no prefix, return `False`.
    b. Check if the exact rule `f"{tool}|cmd:{prefix}"` or the program-only rule `f"{tool}|cmd:{program}"` (where `program` is the first token of the prefix) exists in the `rules` set.
4. If `tool` is in `FILE_TOOLS`:
    a. Calculate the absolute `path` using `_path`. If no path, return `False`.
    b. Iterate through all `rules`: if a rule starts with `f"{tool}|dir:"`, extract the allowed directory.
    c. If the call's `folder` matches the allowed directory exactly, or if the call's folder starts with the allowed directory followed by a path separator, return `True`.
5. If none of the above conditions are met, return `False`.

## Changing it
### Modifying Shell Command Scope Logic
1. Update the regular expression `_SHELL_OPERATORS` if new shell operators need to be excluded from prefix memory.
2. Modify `command_prefix` to handle new command structures or exceptions.
3. If the logic for determining the program/subcommand needs refinement, adjust the regex `_SUBCOMMAND` or the token splitting logic within `command_prefix`.

### Changing File Path Scope Granularity
1. Adjust the logic within `_path` if different path resolution conventions (e.g., handling of `@ROOT`) are required.
2. Modify the directory matching logic in `is_allowed` if subdirectory matching needs to become stricter or looser than `folder.startswith(allowed.rstrip(os.sep) + os.sep)`.

## Contracts & pitfalls
- Shell commands containing shell operators (`;`, `&`, `|`, `>`, `$(`, etc.) are never remembered by `command_prefix` and will result in no rule being generated.
- The `command_prefix` function only captures the first token, and optionally the second token if it matches the `_SUBCOMMAND` regex.
- File path rules (`tool|dir:/abs/folder`) allow for recursive matching: a rule for `/a/b` also covers `/a/b/c`.
- The `_path` function relies on `os.path.normpath` and `os.path.abspath` for canonicalization.
- The `describe` function relies on the structure of the rule string (`|cmd:` or `|dir:`) to correctly generate user-facing text.

## Configuration
No configuration.
