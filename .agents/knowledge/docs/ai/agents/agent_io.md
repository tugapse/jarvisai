# AgentIO (`src/ai/agents/agent_io.py`)

This file defines the I/O abstraction layer (`AgentIO`) that decouples the agent orchestrator from specific user interfaces, handling event emission and user interaction requests.

## Look here to
- How to implement a custom I/O channel for a new UI type.
- Where to find the definitions for agent events like `LLM_REQUEST` or `TOOL_RESULT`.
- How to handle user input when the orchestrator needs an answer from the user.
- What the difference is between `blocking_user_input=True` and `False` in `AgentIO`.

## Not here
- The specific logic for rendering terminal output: handled by [ai/agents/terminal_ui.py](/ai/agents/terminal_ui.md).
- The implementation of the interactive chat UI: handled by [ai/agents/chat_ui/bridge.py](/ai/agents/chat_ui/bridge.md).
- The logic for describing tools for authorization prompts: handled by [ai/agents/tool_preview.py](/ai/agents/tool_preview.md).

## How it works
### Base I/O Channel Operation
1. The orchestrator calls `AgentIO.emit(event: AgentEvent)` to send a state change or log message.
2. The specific implementation (e.g., `ConsoleIO`) receives the event and routes it to the appropriate display function in `TerminalUI` based on `event.type`.
3. If the orchestrator requires user input, it calls `AgentIO.request_user_input()`. If `blocking_user_input` is True, the call blocks until input is received.
4. If the orchestrator needs permission for a gated tool, it calls `AgentIO.request_permission()`, which prompts the user via the I/O implementation and returns 'y', 'n', or 'a'.

### ConsoleIO Execution Flow
1. `ConsoleIO.emit` checks `event.type` and calls the corresponding `TerminalUI` method (e.g., `TerminalUI.header`, `TerminalUI.status`).
2. `ConsoleIO.request_permission` calls `describe_tool_request` from [ai/agents/tool_preview.py](/ai/agents/tool_preview.md) to format the prompt, then uses the built-in `input()` function to gather the choice.
3. `ConsoleIO.request_user_input` uses the built-in `input()` function to gather the user's response.

## Changing it
### Implementing a new I/O backend
1. Inherit from `AgentIO` in a new file.
2. Override `emit(self, event: AgentEvent)` to handle event rendering for the new UI.
3. Override `request_permission(self, tool: str, params: Dict[str, Any])` to implement the authorization prompt logic for the new UI.
4. Override `request_user_input(self, agent: str, prompt: str)` to implement the input gathering for the new UI.

## Contracts & pitfalls
- `AgentEvent` types must be correctly mapped to the display logic within `ConsoleIO.emit` or the custom I/O implementation.
- `blocking_user_input=False` in `AgentIO` implies the caller must handle the turn continuation logic, as `request_user_input` will return an empty string or signal awaiting state.
- `ConsoleIO.request_permission` relies on `ai.agents.tool_preview.describe_tool_request` to generate the prompt text.
- `ConsoleIO.request_user_input` returns an empty string if the user provides no input, which signals the end of the turn in the classic mode.

## Configuration
No configuration.
