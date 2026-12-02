## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ToolPreview | /ai/agents/tool_preview.py |

This component is responsible for generating human-readable, formatted previews of tool calls that require Human-In-The-Loop (HIL) approval. It translates complex tool parameters and operations (like file writes, command execution, or patches) into visually distinct, colored output suitable for display in various user interfaces, including console prompts and web UIs.

It serves as a critical presentation layer within the application architecture. It consumes raw tool definitions and parameters and uses helper functions to structure the output, determining the subject line, body content, and whether an "always" scope applies by consulting [ai/agents/approval_scope.md] and [ai/tools/mcp_admin_tools.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `diff_lines` | Function | Generates a list of lines showing the differences between two strings (search/replace), highlighting additions and deletions with ANSI colors. |
| `_split_chain` | Function | Splits a command string containing shell operators (`&&`, `||`) into logical parts, respecting quotes. |
| `command_lines` | Function | Takes a shell command string and formats it into a list of lines, wrapping long steps according to a calculated terminal width. |
| `request_summary` | Function | Determines the subject and body lines for a specific tool call based on the tool type (`execute_command`, `write_file`, `patch_file`, `delete_file`, or generic). |
| `always_scope` | Function | Determines the scope of an "always" answer for a given tool call by consulting predefined rules. |
| `describe_tool_request` | Function | The primary entry point; combines the subject, body, and "always" scope into a final, formatted list of descriptive lines for a tool request. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component uses several internal functions to handle formatting: `_clip` truncates lines, `_block` structures content previews, `_target` extracts file paths, and `diff_lines` utilizes `difflib.SequenceMatcher` to compare changes. `request_summary` acts as a dispatcher based on the `tool` string to invoke the appropriate formatting logic.
- **Side Effects:** The `_width` function interacts with `shutil.get_terminal_size` to determine terminal dimensions, which is an external system interaction. `request_summary` for `write_file` uses `os.path.exists` to check for file existence.
- **Error Handling:** `_width` includes a `try...except` block to gracefully handle exceptions during terminal size retrieval, defaulting to a safe width of 100.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `difflib`, `os`, `shutil`, `typing`
- **Internal:** [ai/agents/approval_scope.md] (via `ai.agents.approval_scope`), [ai/tools/mcp_admin_tools.md] (via `ai.tools.mcp_admin_tools`)
