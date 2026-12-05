# AgentChatApp (`src/ai/agents/chat_ui/app.py`)

This file manages the entire interactive chat session, handling UI rendering, user input, orchestrator interaction, and session state persistence for the agent.

## Look here to
- How to change the layout between fullscreen and inline terminal modes.
- Where to hook into the command submission flow (`/commands`).
- How to implement custom key bindings for navigation or actions.
- How to manage the asynchronous permission request flow (`_ask_permission`).
- How to trigger context compaction or model switching during a session.
- Where to modify the session ID or pipeline configuration for a new chat instance.

## Not here
- The definition of specific commands or their handlers: see [ai/agents/chat_ui/commands.md](/ai/agents/chat_ui/commands.md).
- The logic for rendering specific UI elements like the header or status bar: see [ai/agents/chat_ui/header.md](/ai/agents/chat_ui/header.md) and [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The core logic for running the agent loop: see [ai/agents/agent.md](/ai/agents/agent.md).
- The mechanism for sharing the session with a web UI: see [ai/agents/chat_ui/server_link.md](/ai/agents/chat_ui/server_link.md).

## How it works
### Initializing the Chat Application
1. `run_agent_chat` calls `AgentChatApp` constructor, which initializes `Transcript`, `Header`, and `ChatIO`.
2. `AgentChatApp.__init__` builds the `AgentChatCompleter` using commands from [ai/agents/chat_ui/commands.md](/ai/agents/chat_ui/commands.md) and constructs the `orchestrator` via `_build_orchestrator`.
3. `_build_orchestrator` calls `build_orchestrator` from [ai/agents/agent.py](/ai/agents/agent.md) to create the orchestrator instance.
4. `_build_application` constructs the `Application` layout, conditionally setting up `HSplit` for fullscreen vs. inline modes.
5. `run_async` determines if fullscreen is active; if so, it enters `_run_fullscreen` using `alt_screen` from [ai/agents/chat_ui/screen.py](/ai/agents/chat_ui/screen.md).
6. `run_async` then calls `self.app.run_async()` to start the prompt-toolkit event loop.

### Submitting a User Message
1. User input triggers key bindings (e.g., Enter) on `self.input`.
2. If input starts with `/`, `submit` routes to the registered command handler.
3. If not a command, `submit` checks state: if busy, the message is queued in `self.state.queued`; otherwise, `_start_turn` is called.
4. `_start_turn` writes the user message, expands mentions using `expand_mentions`, and starts a new `threading.Thread` targeting `_run_turn`.
5. `_run_turn` executes `self.orchestrator.run_loop` and, upon completion, calls `_turn_finished` via `loop.call_soon_threadsafe`.
6. `_turn_finished` calls `_end_turn`, updates state, and checks `self.state.queued` to process the next message.

### Handling Permissions
1. When the orchestrator requires a tool execution, `self.io` calls `_ask_permission`.
2. `_ask_permission` sets `self.permission` and creates an `asyncio.Future`.
3. The UI enters the permission state, rendering the panel via `_permission_text`.
4. User input (Y/N/A) triggers `_answer_permission`, which resolves the `_permission_future`.
5. Once resolved, `_ask_permission` cleans up state and returns the choice.

## Changing it
### Modifying the UI Layout (Fullscreen vs. Inline)
1. Change the logic within `_build_application` to alter the structure of the `HSplit` based on `self.fullscreen`.
2. Adjust the `Condition` filters used in `ConditionalContainer` if the visibility logic for components (e.g., `live`, `input`) needs to change between modes.
3. Update `fullscreen_enabled` in `run_agent_chat` if the condition for enabling fullscreen should change (e.g., checking a different configuration setting).

### Adding a New Command
1. Define the command structure and handler in [ai/agents/chat_ui/commands.md](/ai/agents/chat_ui/commands.md).
2. Ensure the command is registered in `COMMANDS` or added to `pipeline_shortcuts` if it's pipeline-specific.
3. The `AgentChatCompleter` will automatically pick it up because it uses `self.commands`.

### Changing Turn Flow Behavior (e.g., Queueing)
1. Modify `submit` to change the condition under which a message is queued (`self.state.queued.append(stripped)`).
2. Adjust the logic in `_turn_finished` to handle queued messages differently or to skip them entirely.

## Contracts & pitfalls
- The UI thread relies on the orchestrator running in a separate worker thread (`_run_turn`) and communicating results back via `loop.call_soon_threadsafe`.
- Input handling must respect `PERMISSION_GRACE_SECONDS` to prevent premature permission approvals.
- The `_run_turn` thread must correctly handle cancellation via `self.orchestrator.cancel()` to prevent resource leaks.
- When sharing (`self.share=True`), the `_connect_link` thread must successfully establish the connection before the UI loop starts, or the UI will operate without web synchronization.
- The `_apply_completion` method assumes that if a path is selected, the user intends to continue browsing within that directory.

## Configuration
No configuration.
