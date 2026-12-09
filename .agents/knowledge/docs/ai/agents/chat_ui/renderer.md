# Renderer (`src/ai/agents/chat_ui/renderer.py`)

This file provides pure rendering helpers, primarily generating ANSI strings for displaying agent interactions, status updates, and permission prompts within the chat UI.

## Look here to
- How to format the summary line for a tool call result (`render_tool_line`).
- What the structure of the live, non-committed UI state (`LiveState`) is and how to update it.
- How to render the initial welcome banner (`render_banner`) for a new session.
- How to process an incoming `AgentEvent` into a committed transcript line (`render_event`).
- How to display the required user permission prompt for a tool call (`render_permission_panel`).

## Not here
- The definition of `AgentEvent` or `AgentEventType`: found in [ai/agents/agent_io.md](/ai/agents/agent_io.md).
- The logic for rendering Markdown content: handled by [ai/agents/chat_ui/markdown.md](/ai/agents/chat_ui/markdown.md).
- The core terminal size detection logic: uses `shutil.get_terminal_size` but the primary UI context is in [ai/agents/terminal_ui.md](/ai/agents/terminal_ui.md).

## How it works
### Rendering a User Message
1. `render_user_message` takes the user's text and calculates the available width.
2. It iterates over lines, wrapping text using `textwrap.wrap` based on the available width.
3. Each wrapped part is formatted with specific ANSI color codes and padding to create the shaded block appearance.

### Rendering an Agent Message
1. `render_message` checks the `narration` flag.
2. If `narration` is true, it calls `render_markdown` from [ai/agents/chat_ui/markdown.md](/ai/agents/chat_ui/markdown.md) to render the text in dim, indented narration format.
3. If narration is false, it renders the message as a primary bulleted answer using `render_markdown` and prepends a bullet marker.

### Processing an Agent Event into Transcript Output
1. `render_event` acts as a dispatcher based on `event.type`.
2. For `AgentEventType.TOOL_CALL`, it calls `render_tool_line` to format the pending call.
3. For `AgentEventType.TOOL_RESULT`, it calls `summarize_result` to determine success/failure, then formats the result line.
4. For `AgentEventType.MESSAGE`, it calls `render_message`.
5. For `AgentEventType.HEADER`, it checks for `resumed` to decide if the header should be rendered.
6. For other types, it returns `None` if the event is live-only.

### Grouping Events into a Transcript Step
1. `TranscriptFormatter.feed` receives an `AgentEvent`.
2. If the event is a `TOOL_CALL`, it first calls `self.flush()` to output any previously pending tool call, then stores the new call in `self._pending`.
3. If the event is a `TOOL_RESULT` and matches the pending call, it renders the result line and clears `self._pending`.
4. If the event is a `MESSAGE` and its text matches the current step key (`self._step`), it calls `self.flush()` to output the pending tool call before outputting the message.
5. Otherwise, it renders the event using `render_event` and calls `self.flush()` to output any pending tool call before the message.

## Changing it
### Modifying Tool Call Argument Summarization
1. Adjust the logic within `summarize_params` to prioritize different keys or change the truncation limits (`MAX_ARG_LEN`).
2. If you need to support a new parameter type, update the logic in `summarize_params` to handle it before the generic JSON dump fallback.

### Changing the Live State Display
1. Modify the `LiveState` dataclass definition to add or remove tracked metrics (e.g., adding `memory_usage`).
2. Update `render_live_line` to incorporate the new state field into the displayed details or task/queued sections.

### Altering Turn Summary Logic
1. Modify the `labels` dictionary within `render_turn_summary` to change the text or color associated with a specific `reason` (e.g., changing "max_iterations" text).
2. Adjust the calculation of `stats` by modifying how `state.elapsed()` or `state.turn_steps` are used.

## Contracts & pitfalls
- `render_event` assumes that `AgentEvent.TOOL_RESULT` events correctly correspond to a previously queued `AgentEventType.TOOL_CALL` via the tool name.
- `TranscriptFormatter` relies on `_same_text_key` to correctly identify when a message narration matches the current step header; changes to text formatting could break this matching.
- `render_tool_line` relies on `summarize_result` to correctly determine if a result is "ok" based on the `status` field in the result dictionary.
- `LiveState.start_turn` must be called correctly before any turn begins to ensure `elapsed()` returns a meaningful duration.

## Configuration
No configuration.
