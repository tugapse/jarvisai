# Chat UI Renderer (`src/ai/agents/chat_ui/renderer.py`)

This file is responsible for converting structured agent events and state data into formatted ANSI strings suitable for display in the chat user interface.

## Look here to
- how to format the live status line when the agent is busy (`render_live_line`)
- what the structure of the turn summary output should be (`render_turn_summary`)
- how to render the initial welcome banner for a new session (`render_banner`)
- how to display a tool call result, including success/failure summaries (`render_tool_line`)
- how to render the interactive permission prompt for tool execution (`render_permission_panel`)

## Not here
- the core logic for agent state transitions or event generation ([ai/agents/agent_io.md]).
- the definition of agent events themselves ([ai/agents/agent_io.md]).
- the logic for how markdown text is rendered into UI elements ([ai/agents/chat_ui/markdown.md]).
- the terminal size detection logic ([ai/agents/terminal_ui.py]).

## How it works
### Rendering a User Message
1. `render_user_message` takes user text and wraps it based on terminal width.
2. It iterates over wrapped lines, applying specific ANSI styling (GREY, USER_BG) for the first line.
3. It returns a multi-line string prefixed by a newline.

### Rendering an Agent Message
1. `render_message` determines if narration is required.
2. If narration is true, it calls `render_markdown` from [ai/agents/chat_ui/markdown.md] with base GREY styling and indents the result.
3. If narration is false, it calls `render_markdown` and prefixes the first line with a green bullet (`BULLET`).

### Rendering a Tool Call Line
1. `render_tool_line` first calls `summarize_params` to create a one-line argument summary.
2. If `has_result` is false, it returns a green bullet indicating the call.
3. If `has_result` is true, it calls `summarize_result` to check success.
4. If successful, it appends a summary tail; if failed, it renders a red bullet and a detailed error line using `ELBOW`.

### Processing an Agent Event
1. `render_event` acts as a dispatcher based on `event.type`.
2. For `TOOL_CALL`, it calls `render_tool_line` to hold the call.
3. For `TOOL_RESULT`, it checks if it matches a pending call in `TranscriptFormatter` and renders the final result line.
4. For `MESSAGE`, it calls `render_message`.
5. For `HEADER`, it checks for the `resumed` flag to suppress noise in chat mode.

### Formatting the Transcript History
1. `TranscriptFormatter.feed` processes events sequentially.
2. If a `TOOL_CALL` arrives, it calls `flush()` to output any previously held tool calls, then stores the new call in `self._pending`.
3. If a `TOOL_RESULT` arrives and matches `self._pending`, it renders the final tool line and clears `self._pending`.
4. If a `MESSAGE` arrives and matches the current step, it calls `flush()` to output the held tool call before printing the message.

## Changing it
### Adjusting Tool Argument Summarization
1. Modify `_PAYLOAD_KEYS` in `src/ai/agents/chat_ui/renderer.py` to include new keys that should be prioritized in `summarize_params`.
2. Update `MAX_ARG_LEN` if the summary needs to be longer or shorter.

### Modifying Turn Summary Logic
1. Change the `labels` dictionary within `render_turn_summary` to alter the text or color associated with a specific `reason` (e.g., changing "cancelled" to a different status).
2. Adjust the logic in `render_turn_summary` to change how `format_duration` or `format_tokens` are displayed in the summary string.

### Changing Banner Presentation
1. Modify the `ROBOT_ART` list or `ROBOT_WIDTH` constant to change the visual appearance of the robot in `render_banner`.
2. Adjust the logic in `render_banner` to change which fields (model, pipeline, etc.) are displayed or how they are truncated.

## Contracts & pitfalls
- `LiveState.start_turn()` must be called before any other state updates to correctly initialize timing and flags.
- `TranscriptFormatter` relies on `_same_text_key` to correctly match narration to the current step header; changes to text formatting in `render_message` might break this matching.
- `render_tool_line` assumes that if `has_result` is false, the call is pending and should be displayed as a green bullet.
- `render_permission_panel` relies on `ai.agents.tool_preview.request_summary` to provide consistent `subject` and `body` for display.

## Configuration
No configuration.
