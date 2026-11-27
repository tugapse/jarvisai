## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ChatIO | [agents/chat_ui/bridge.py](/agents/chat_ui/bridge.py) |

This component provides the necessary thread bridge between the main orchestrator (running in a worker thread) and the asynchronous chat UI loop. Its primary responsibility is managing the flow of events from the agent execution context to the UI, handling state updates, and coordinating interactions that require UI intervention, such as permission requests.

It functions as a critical interface layer within the application architecture. It wraps the `LiveState` to ensure thread-safe state mutation and uses the provided `permission_handler` to block the worker thread until the UI loop resolves a decision, effectively mediating between the synchronous worker environment and the asynchronous UI environment.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ChatIO` | Class | Implements `AgentIO` for the interactive chat UI, managing state, output, and permissions. |
| `ChatIO.emit` | Method | Processes an incoming `AgentEvent`, updating the shared `LiveState` and printing formatted output to the UI. |
| `ChatIO.flush` | Method | Prints any pending tool call output when the turn is interrupted or finalized. |
| `ChatIO.on_token` | Method | Handles per-token updates from the LLM connector, incrementing token counts and invalidating the UI state. |
| `ChatIO.request_permission` | Method | Initiates a permission request by running the handler on the UI loop, blocking the worker thread until a result is returned. |
| `ChatIO.cancel_pending` | Method | Cancels a pending permission future, effectively treating the request as a denial. |
| `ChatIO.request_user_input` | Method | Placeholder method intended for user input requests, currently disabled by configuration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `emit` method uses a switch-like structure based on `AgentEventType` to selectively update fields within the `LiveState` (e.g., setting `state.phase` for `TOOL_CALL`). Permission requests utilize `asyncio.run_coroutine_threadsafe` to bridge the worker thread to the UI's event loop, blocking until the future resolves.
- **Side Effects:** Writes to `sys.stdout` via the `write` callable, mutates the shared `LiveState` object, and calls the `invalidate` callable to trigger UI redraws.
- **Error Handling:** In `request_permission`, exceptions or cancellations during the future resolution are caught, resulting in a `PERMISSION_NO` return. The `_drain_output` method includes a `try...except` block around `stdout.flush()` to handle potential I/O errors.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `concurrent.futures`, `sys`, `time`, `typing`.
- **Internal:** [ai.agents.agent_io.AgentEvent](/ai/agents/agent_io.md), [ai.agents.agent_io.AgentEventType](/ai/agents/agent_io.md), [ai.agents.agent_io.AgentIO](/ai/agents/agent_io.md), [ai.agents.agent_io.PERMISSION_NO](/ai/agents/agent_io.md), [ai.agents.chat_ui.renderer.LiveState](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.TranscriptFormatter](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.renderer.summarize_params](/ai/agents/chat_ui/renderer.md).