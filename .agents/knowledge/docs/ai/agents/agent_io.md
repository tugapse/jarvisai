# AgentIO (`src/ai/agents/agent_io.py`)

This file defines the abstract interface (`AgentIO`) for the agent orchestrator to communicate with external systems, such as the terminal or a chat UI, handling event emission and user interaction requests.

## Look here to
- How do I switch from terminal interaction to a different UI mode?
- Where is the logic for displaying tool authorization prompts?
- How should I handle the different types of events emitted by the orchestrator?
- What are the differences between `blocking_user_input=True` and `False` in `AgentIO`?

## Not here
- The implementation details of the terminal display logic: handled by [ai/agents/terminal_ui.py](/ai/agents/terminal_ui.md).
- The specific implementation for interactive chat UIs: handled by [ai/agents/chat_ui/bridge.py](/ai/agents/chat_ui/bridge.md).
- The definition of the `AgentEvent` structure itself: defined here, but its usage context is in the orchestrator.

## How it works
### Base I/O Channel Operation
1. The orchestrator emits an `AgentEvent` via `AgentIO.emit()`.
2. The concrete implementation (e.g., `ConsoleIO`) receives the event and routes it based on `event.type` to the appropriate display function (e.g., `TerminalUI.header`, `TerminalUI.status`).
### Requesting Permission
1. The orchestrator calls `AgentIO.request_permission(tool, params)`.
2. `ConsoleIO` intercepts this, calls `ai.agents.tool_preview.describe_tool_request` to format the prompt, prints it to the console, and blocks waiting for user input (`input()`).
3. It returns `"y"`, `"n"`, or `"a"` based on the user's typed response.
### Requesting User Input
1. The orchestrator calls `AgentIO.request_user_input(agent, prompt)`.
2. `ConsoleIO` blocks execution and reads input from the standard input stream using `input()`.

## Changing it
### Switching to a Non-Blocking User Input Mode
1. In the desired `AgentIO` subclass, set `blocking_user_input = False`.
2. Modify the logic calling `request_user_input` in the orchestrator to handle the returned state (instead of assuming a blocking answer).
3. Ensure the caller is prepared to process the return value when it is not an empty string.

### Customizing Terminal Event Rendering
1. Identify the `AgentEventType` in `ConsoleIO.emit()` that needs modification (e.g., `AgentEventType.STATUS`).
2. Update the corresponding call to `TerminalUI` (e.g., `TerminalUI.status(...)`) to change how the event is visually represented.

## Contracts & pitfalls
- `ConsoleIO` assumes that if `AgentEventType.TOOL_CALL` is received, and `event.data.get("gated")` is false, it should be displayed via `TerminalUI.agent_step`.
- `request_user_input` in `ConsoleIO` returns an empty string if the user provides no input, which signals the end of the turn.
- The `blocking_user_input` attribute dictates whether the calling loop should pause or return control to the caller.
- `ConsoleIO` silently ignores `LLM_REQUEST` and `TOOL_RESULT` events.

## Configuration
No configuration.
