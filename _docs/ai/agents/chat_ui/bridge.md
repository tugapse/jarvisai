## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ChatIO | /ai/agents/chat_ui/bridge.py |

This component serves as the critical thread bridge between the asynchronous worker threads (orchestrator) and the main asynchronous event loop managing the Chat UI. Its primary responsibility is to manage the flow of events—such as status updates, LLM requests, tool calls, and results—from the background processing threads into the UI context, ensuring that state changes are correctly reflected and rendered.

It acts as the primary interface layer for the UI to interact with the agent execution lifecycle. It encapsulates the logic for rendering output, managing shared state via [LiveState](/ai/agents/chat_ui/renderer.md), and handling blocking operations like permission requests by coordinating futures between the worker thread and the UI's event loop.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatIO` | Class | AgentIO implementation used by the interactive chat UI. |
| `emit(event: AgentEvent) -> None` | Method | Processes an incoming `AgentEvent`, updating the shared state and writing formatted output to the console. |
| `flush() -> None` | Method | Prints any tool call that is currently pending a result, typically when the turn is interrupted. |
| `on_token(token: str) -> None` | Method | Handles per-token callbacks from the LLM connector, updating token counts and triggering a UI redraw. |
| `request_permission(tool: str, params: Dict[str, Any]) -> str` | Method | Initiates a permission request, blocking the worker thread until the UI loop resolves the associated future. |
| `cancel_pending() -> None` | Method | Cancels any pending permission request future, effectively treating it as a denial. |
| `request_user_input(agent: str, prompt: str) -> str` | Method | Requests user input; currently disabled as `blocking_user_input` is set to False. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `emit` method uses a switch-like structure based on `AgentEventType` to selectively update fields within the `LiveState` object (e.g., setting `state.phase` upon `AgentEventType.LLM_REQUEST`). The `request_permission` method uses `asyncio.run_coroutine_threadsafe` to safely bridge a coroutine from the worker thread into the UI's event loop, blocking the worker thread until the result is available.
- **Side Effects:** Writes to `sys.stdout` via the `self.write` callable, which handles committed (ANSI) output. It also calls `self.invalidate()` to trigger UI redraws, and `_drain_output` explicitly calls `stdout.flush()` and `time.sleep()`.
- **Error Handling:** In `request_permission`, exceptions during future resolution (including `concurrent.futures.CancelledError`) are caught, resulting in a return value of `PERMISSION_NO`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `concurrent.futures`, `sys`, `time`, `typing`.
- **Internal:** [ai/agents/agent_io.py](/ai/agents/agent_io.md), [ai/agents/chat_ui/renderer.py](/ai/agents/chat_ui/renderer.md).
