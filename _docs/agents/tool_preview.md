## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tool_preview** | [agents/tool_preview.py](/agents/tool_preview.py) |

This component is responsible for generating human-readable, formatted previews of tool calls that require Human-In-the-Loop (HIL) approval. It translates complex tool parameters and operations (like file patching or command execution) into visually digestible output suitable for various user interfaces, including console and web UIs.

It acts as a presentation layer utility within the agent framework. It consumes tool definitions and parameters, utilizing helper functions to format paths, diffs, and command structures before presenting the final, color-coded summary to the user, often in conjunction with logic from [ai.agents.approval_scope](/ai/agents/approval_scope.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `diff_lines` | Function | Generates a list of strings showing line-by-line differences between two strings (search and replace), highlighting additions (green) and deletions (red). |
| `command_lines` | Function | Formats a shell command string into a multi-line, readable format, respecting terminal width and breaking down chained commands (`&&`, `||`). |
| `request_summary` | Function | Returns a tuple containing a subject string and a list of body lines, summarizing the action of a specific tool call based on its type. |
| `always_scope` | Function | Determines and returns a string describing the scope of an "always" answer for a given tool call, or `None` if the tool call is specific. |
| `describe_tool_request` | Function | Orchestrates the summary generation, returning a list of lines that describes the tool request, including the tool name, subject, body, and the "always" scope. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module contains several specialized functions: `_clip` truncates lines to a maximum length; `_block` formats content previews with color and truncation; `_target` extracts file/path information; `diff_lines` uses `difflib.SequenceMatcher` to compare text; `_split_chain` parses complex shell logic chains; and `command_lines` uses `textwrap` to format commands based on terminal width. `request_summary` acts as a dispatcher based on the `tool` string.
- **Side Effects:** Reads terminal size information via `shutil.get_terminal_size` in `_width()`, which involves system interaction. It also uses `os.path.exists` in `request_summary` when handling `write_file`.
- **Error Handling:** `_width()` includes a `try...except` block to gracefully handle exceptions during terminal size retrieval, falling back to a default width of 100.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `difflib`, `os`, `shutil`, `typing`, `textwrap`.
- **Internal:** [ai.agents.approval_scope](/ai/agents/approval_scope.md), [ai.tools.mcp_admin_tools](/ai/tools/mcp_admin_tools.md).