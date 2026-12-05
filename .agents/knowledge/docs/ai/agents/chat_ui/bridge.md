# ChatIO (`src/ai/agents/chat_ui/bridge.py`)

This file implements the `AgentIO` interface specifically for the interactive chat UI, managing the thread communication between the worker thread and the asynchronous UI loop.

## Look here to
- How to trigger a UI redraw after an event is processed?
- Where is the logic for handling permission requests from the worker thread?
- How is the latest answer text (`self.last_answer`) captured after an interaction?
- What happens when an `AgentEventType.TOOL_CALL` occurs?
- How to ensure output is flushed before a permission prompt appears?

## Not here
- The definition of `AgentEvent` or `AgentEventType`: found in [ai/agents/agent_io.md](/ai/agents/agent_io.md).
- The logic for formatting status or feed text: handled by `TranscriptFormatter` in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The core mechanism of the UI loop or state management: handled by `LiveState` in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).

## How it works
### Processing an Agent Event
1. An `AgentEvent` is received via `emit(event)`.
2. If `self.mirror` is set, the event is mirrored to the web run event shape.
3. Based on `event.type` (`t`), the `LiveState` (`self.state`) is mutated (e.g., setting `state.phase` for `LLM_REQUEST`, updating `state.tool` for `TOOL_CALL`).
4. If the event is `MESSAGE` and contains non-narration text, `self.last_answer` is updated.
5. Text is generated using `self.formatter.status()` or `self.formatter.feed(event)`.
6. If text is generated, it is written via `self.write(text)`.
7. Finally, `self.invalidate()` is called to request a UI redraw.

### Handling Permission Requests
1. A call to `request_permission(tool, params)` is made from the worker thread.
2. Checks are performed to ensure `self.permission_handler` and `self.loop` are available and `self.state.cancelling` is false.
3. `self.state.phase` is set to "waiting for permission", and `self._drain_output()` is called.
4. The UI handler is executed asynchronously using `asyncio.run_coroutine_threadsafe` on `self.loop`, storing the resulting `Future` in `self._pending_permission`.
5. The worker thread blocks on `future.result()`, returning the result or `PERMISSION_NO` upon exception.
6. In the `finally` block, `self._pending_permission` is cleared and `self.state.phase` is reset to "working".

### Flushing Pending Tool Output
1. `flush()` is called to print output for a tool call that is waiting for a result.
2. `self.state.tool` is cleared.
3. Text is generated using `self.formatter.flush()`.
4. If text exists, it is written via `self.write(text)`.

## Changing it
### Modifying how Status/Message Text is Rendered
1. Modify the logic within `emit(event)` where `text` is determined: `text = self.formatter.status(...)` or `text = self.formatter.feed(event)`.
2. If the logic needs to change how `self.last_answer` is captured, adjust the condition: `elif t == AgentEventType.MESSAGE and not event.data.get("narration") and (event.text or "").strip():`.

### Changing Permission Request Behavior
1. Modify `request_permission` to change the default return value if `self.permission_handler` is missing or if `self.state.cancelling` is true, currently returning `PERMISSION_NO`.
2. If the blocking behavior needs to change, alter the use of `asyncio.run_coroutine_threadsafe` or the subsequent `future.result()` call.

## Contracts & pitfalls
- The `write` callable must be thread-safe, as it is called from the worker thread.
- The `invalidate` callable must be thread-safe, as it is called from the worker thread to signal the UI loop.
- `request_permission` blocks the worker thread until the UI loop resolves the future; if the UI loop is unresponsive, the worker thread will block indefinitely unless `cancel_pending()` is called.
- `self.blocking_user_input` is currently `False`, meaning `request_user_input` is effectively a no-op.

## Configuration
No configuration.
