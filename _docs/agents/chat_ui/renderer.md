## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **renderer.py** | [agents/chat_ui/renderer.py](/agents/chat_ui/renderer.py) |

This component provides a comprehensive set of pure rendering helpers specifically designed for the agent chat User Interface. Its primary responsibility is to translate abstract agent events and state changes into formatted ANSI strings suitable for display in a terminal environment, ensuring compatibility with `prompt_toolkit`'s raw output patching.

It acts as the presentation layer for the agent's interaction flow, taking events from the orchestration layer (like those from [ai.agents.agent_io.AgentEvent](/ai/agents/agent_io.py)) and formatting them into visual components such as status lines, tool call summaries, user messages, and turn summaries. It integrates state management via the [LiveState](/agents/chat_ui/renderer.py#livestate) dataclass to render dynamic, real-time updates during an agent's execution.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LiveState` | Class | Mutable state tracking the current execution status of the agent turn (busy status, tokens, phase, etc.). |
| `_truncate` | Function | Truncates a string to a specified limit, ensuring readability. |
| `_indent` | Function | Indents a string by a specified prefix. |
| `visible_len` | Function | Calculates the visible length of a string, ignoring ANSI escape codes. |
| `terminal_width` | Function | Attempts to determine the current terminal width, falling back to a default if unsuccessful. |
| `_display_path` | Function | Normalizes file paths for display, replacing root markers and expanding user home directory. |
| `format_tokens` | Function | Formats a raw token count into a human-readable string (e.g., "1.2k"). |
| `format_duration` | Function | Formats a time duration in seconds into a readable string (e.g., "5m 30s"). |
| `summarize_params` | Function | Generates a concise, one-line summary of a tool's arguments. |
| `_key_error_line` | Function | Extracts the most relevant failure line from a command's standard error output. |
| `summarize_result` | Function | Determines if a tool result was successful and generates a short descriptive summary. |
| `render_user_message` | Function | Renders a user's message into a shaded, formatted block. |
| `render_message` | Function | Renders an agent's message, either as a narrative (dim) or a final answer (bulleted). |
| `render_tool_line` | Function | Renders a single line representing a tool call, including success or failure summaries. |
| `render_event` | Function | Converts a single `AgentEvent` into its appropriate committed output string, or `None` if it is live-only. |
| `render_status_line` | Function | Renders the header line indicating the agent's current status and phase. |
| `render_turn_summary` | Function | Generates the final summary line that closes a completed agent turn. |
| `render_banner` | Function | Generates the initial welcome card displayed when the chat session starts. |
| `render_live_line` | Function | Renders the dynamic, real-time status line displayed while the agent is actively working. |
| `render_status_bar` | Function | Renders the persistent status bar at the bottom of the UI. |
| `render_transcript` | Function | Renders the history of past messages for resumed sessions. |
| `render_permission` | Function | Renders the interactive approval box for tool usage permissions. |
| `render_permission_answer` | Function | Renders the confirmation line that appears in the transcript after a permission choice is made. |
| `TranscriptFormatter` | Class | Manages the grouping of sequential events (like holding a tool call until its result arrives) into cohesive chat steps. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component relies heavily on state management via `LiveState` and event processing via `TranscriptFormatter`. The rendering functions use ANSI escape codes to apply styling (color, bolding, dimming) based on the event type or state. `TranscriptFormatter` implements a buffering mechanism (`_pending`) to ensure that a `TOOL_CALL` and its corresponding `TOOL_RESULT` are rendered together on a single line, which is crucial for a clean transcript view.
- **Side Effects:** The code interacts with the filesystem via `shutil.get_terminal_size` (in `terminal_width`) and `os.path.expanduser` (in `_display_path`). It does not perform network I/O or process spawning directly, but its output is designed to be consumed by a UI layer that handles I/O.
- **Error Handling:** `terminal_width` uses a `try...except` block to handle potential failures when querying terminal size. `summarize_result` includes fallback logic to derive failure details from `stderr` or `returncode` if the result dictionary is incomplete.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `re`, `shutil`, `textwrap`, `time`, `dataclasses`, `typing`.
- **Internal:** [ai.agents.agent_io.AgentEvent](/ai/agents/agent_io.py), [ai.agents.agent_io.AgentEventType](/ai/agents/agent_io.py), [ai.agents.terminal_ui.TerminalUI](/ai/agents/terminal_ui.py), [ai.agents.chat_ui.markdown.render_markdown](/ai/agents/chat_ui/markdown.py), [ai.agents.tool_preview.always_scope](/ai/agents/tool_preview.py), [ai.agents.tool_preview.request_summary](/ai/agents/tool_preview.py).