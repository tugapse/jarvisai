# AgentChatApp (`src/ai/agents/chat_ui/app.py`)

This file manages the entire interactive chat session, handling UI rendering, user input, orchestrator interaction, and session persistence for the agent.

## Look here to
- how to change the terminal layout between fullscreen and inline modes
- where to hook into the chat flow to intercept user input before submission
- how to implement custom key bindings for the chat interface
- how to manage session state transitions like starting, ending, or interrupting a turn
- how to integrate external web UI commands into the local chat loop
- how to trigger model switching or memory compaction during a session

## Not here
- The definition of available commands and their handlers: see [ai/agents/chat_ui/commands.md](/ai/agents/chat_ui/commands.md).
- The logic for running the core agent loop: see [ai/agents/agent.md](/ai/agents/agent.md).
- How to render specific UI elements like the header or status bar: see [ai/agents/chat_ui/header.md](/ai/agents/chat_ui/header.md) and [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The mechanism for sharing state with a remote web UI: see [ai/agents/chat_ui/server_link.md](/ai/agents/chat_ui/server_link.md).

## How it works
### Initializing the Chat Application
1. `AgentChatApp.__init__` initializes components: sets up `Transcript`, `Header`, and `ChatIO`.
2. `self.orchestrator = self._build_orchestrator(pipeline)` builds the orchestrator using `ai.agents.agent.build_orchestrator`.
3. `self.io = ChatIO(...)` creates the IO handler, linking state and callbacks.
4. `self.app = self._build_application()` constructs the `prompt_toolkit.Application` based on `self.fullscreen`.

### Running the Chat (CLI Entry)
1. `run_agent_chat` instantiates `AgentChatApp` and calls `app.run()`.
2. `AgentChatApp.run` calls `asyncio.run(self.run_async())`.
3. `run_async` checks `self.fullscreen`:
    - If `True`, it enters `_run_fullscreen` which uses `alt_screen` and `capture_output` before calling `self.app.run_async()`.
    - If `False`, it patches stdout, prints the banner, calls `show_history()`, and then calls `self.app.run_async()`.
4. `self.app.run_async()` starts the interactive loop, driven by key bindings.
5. Upon exit, `run_async` ensures `self.orchestrator.close()` is called in the executor.

### Handling User Input Submission
1. A user presses Enter in `self.input` (filtered by `typing`).
2. If the input has a completion, `_apply_completion` is called.
3. Otherwise, `self.submit(text)` is called.
4. If the text starts with `/`, the command handler is executed via `cmd.handler(self, arg)`.
5. If not a command, and not busy, `_start_turn(text)` is called.
6. `_start_turn` writes the user message, calls `expand_mentions(text)` to resolve `@mentions`, and starts a new `threading.Thread` running `_run_turn`.

### Executing a Turn
1. `_run_turn` calls `self.orchestrator.run_loop(prompt, self.session_id)`.
2. Upon completion (or error), `finally` block schedules `_turn_finished` on the asyncio loop.
3. `_turn_finished` handles the result:
    - If it's a detached turn, it discards the result and checks for a waiting message.
    - Otherwise, it calls `_end_turn(reason)`.
4. `_end_turn` updates state, writes the summary, and checks `self.state.queued` to start the next turn immediately.

### Handling Permissions
1. When the orchestrator requires permission, `self.io` calls `self._ask_permission(tool, params)`.
2. `_ask_permission` sets up an `asyncio.Future`, updates the UI state, and waits for user input via `await self._permission_future`.
3. User input triggers `_answer_permission`, which sets the future result, allowing `_ask_permission` to complete.

## Changing it
### Modifying the UI Layout (Fullscreen vs. Inline)
1. Update the logic within `AgentChatApp._build_application` to change how `body` is constructed based on `self.fullscreen`.
2. Adjust the `Condition` filters applied to `ConditionalContainer` elements if the visibility logic needs refinement.

### Changing Command Execution Flow
1. Modify `AgentChatApp.submit` to alter how `/` commands are processed, potentially adding checks before calling `cmd.handler`.
2. If a command needs to interact with the UI state, ensure the command handler receives `self` (the `AgentChatApp` instance) to access methods like `self.write` or `self.flash`.

### Implementing a New UI Interaction (e.g., a new key binding)
1. Define the new key binding logic within `AgentChatApp._key_bindings`.
2. Ensure the new binding uses the correct `filter` (e.g., `typing`, `in_permission`) to control when it is active.
3. If the new interaction requires state change, call the appropriate setter methods on `self` and ensure `self.invalidate()` is called afterward.

## Contracts & pitfalls
- The orchestrator runs in a separate `threading.Thread` (`self.worker`), and results must be communicated back to the main asyncio loop via `self.loop.call_soon_threadsafe`.
- `self.write()` must only be called from threads that are safe to write to the UI loop, or it must be called via `self.invalidate()` after state changes.
- When interrupting (`interrupt`), the running worker thread is detached (`self._detached = self.worker`), and its result is discarded upon return, which is a known behavior.
- `expand_mentions` relies on `os.path.isfile` and `os.path.getsize` succeeding; failure results in a logged error message in the transcript.
- The `_ask_permission` flow relies on `PERMISSION_GRACE_SECONDS` to prevent immediate approval of input typed right after the panel appears.

## Configuration
No configuration.
