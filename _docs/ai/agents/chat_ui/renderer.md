## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Renderer | /ai/agents/chat_ui/renderer.py |

This component provides a suite of pure rendering helpers responsible for formatting all visual output displayed to the user within the agent chat interface. Since all output strings are ANSI-encoded, they are designed to be safely printed via `prompt_toolkit` from any thread, ensuring unit testability without requiring a live terminal environment.

It acts as the presentation layer for the entire agent interaction loop. It consumes structured events from the orchestrator, such as `AgentEvent`s from [ai/agents/agent_io.md], and transforms them into visually distinct, formatted strings—including user messages, tool call summaries, status headers, and turn summaries—which are then displayed to the user.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `LiveState` | Class | Mutable state tracking the real-time progress of an agent turn (e.g., busy status, token count, current phase). |
| `_truncate` | Function | Truncates a string to a specified limit while preserving word boundaries. |
| `_indent` | Function | Indents a given string by a specified prefix. |
| `visible_len` | Function | Calculates the visible length of a string after stripping ANSI escape codes. |
| `terminal_width` | Function | Attempts to determine the current terminal width, falling back to a default value if an error occurs. |
| `_display_path` | Function | Normalizes file paths for display, replacing internal root markers and expanding user home directories. |
| `format_tokens` | Function | Converts a raw token count integer into a human-readable string (e.g., "1.5k"). |
| `format_duration` | Function | Converts a float representing time in seconds into a formatted string (e.g., "2m 30s"). |
| `summarize_params` | Function | Generates a concise, one-line summary of the arguments passed to a specific tool. |
| `_key_error_line` | Function | Scans the lines of an error stream to find the most relevant line indicating a failure. |
| `summarize_result` | Function | Determines if a tool execution was successful and generates a short descriptive summary of the result. |
| `render_user_message` | Function | Formats a user's input message with appropriate styling and wrapping. |
| `render_message` | Function | Formats an agent's response, either as a narrative block or a final answer. |
| `render_tool_line` | Function | Renders a single line representing a tool call, including success or failure summaries. |
| `render_event` | Function | Converts a single `AgentEvent` into its corresponding committed output string, handling various event types. |
| `render_status_line` | Function | Renders the header line indicating the agent's current status and phase. |
| `TranscriptFormatter` | Class | Manages the grouping of sequential events into logical steps for the chat transcript, handling tool call buffering. |
| `render_turn_summary` | Function | Generates the final summary banner that closes a completed agent turn. |
| `render_banner` | Function | Generates the initial welcome card displayed when a chat session starts. |
| `render_card` | Function | Creates the visual border structure for displaying information cards (like the banner). |
| `render_live_line` | Function | Renders the dynamic, updating line shown while the agent is actively processing a turn. |
| `render_status_bar` | Function | Renders the persistent status bar showing model, session ID, and pipeline status. |
| `render_transcript` | Function | Renders the history of past messages for a resumed session. |
| `render_permission` | Function | Generates the interactive prompt box asking the user for permission to execute a tool. |
| `render_permission_answer` | Function | Formats the confirmation message that appears in the transcript after a permission choice is made. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component relies on several helper functions to abstract formatting logic. `TranscriptFormatter` is central, managing the state of pending tool calls to ensure that a tool call and its subsequent result appear on a single, coherent line in the transcript. Event processing in `render_event` uses a switch-like structure based on `AgentEventType` to dispatch rendering logic for different interaction types.
- **Side Effects:** The functions themselves are generally stateless renderers. However, `terminal_width` uses `shutil.get_terminal_size`, which interacts with the operating system environment. `render_banner` uses `os.path.expanduser` to resolve paths relative to the user's home directory.
- **Error Handling:** `terminal_width` includes a `try...except` block to handle potential failures when querying terminal size. `summarize_result` includes logic to fall back to `stderr` or `returncode` if standard result fields are missing or indicate failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `re`, `shutil`, `textwrap`, `time`, `dataclasses`, `typing`
- **Internal:** [ai/agents/agent_io.md] (for `AgentEvent`, `AgentEventType`), [ai/agents/terminal_ui.md] (for `TerminalUI`), [ai/agents/chat_ui/markdown.md] (for `render_markdown`), [ai/agents/tool_preview.md] (for `always_scope`, `request_summary`)
