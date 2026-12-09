# StreamOrchestrator (`src/ai/services/stream_orchestrator.py`)

This file manages the end-to-end processing pipeline for a token stream received from an AI model, handling sanitization, routing to UI/Tool handlers, and interfacing with voice and output systems.

## Look here to
- How to modify the token sanitization process to handle specific Unicode characters differently.
- Where to inject a custom callback when a tool call is detected during streaming.
- How to ensure the conversation history (`accumulated_text`) is correctly populated when native dictionary tool calls occur.
- How to control the final output state after the stream generator is exhausted.

## Not here
- The specific logic for formatting text for display is in `ai/color.md` (via `ai.color.Color`).
- The core logic for deciding if a token should trigger a UI display or a tool execution resides in the `handler_manager` ([ai/services/stream_orchestrator.py](ai/services/stream_orchestrator.md) via `self.handler`).
- The underlying mechanism for voice interaction is encapsulated in `ai/modules/voice/speech_bridge.md` ([ai/modules/voice/speech_bridge.md](ai/modules/voice/speech_bridge.md)).

## How it works
### Processing a Token Stream
1. The `run` method iterates over the `stream_generator`.
2. If `raw_token` is a `dict`, it is treated as a native tool call: it is appended to `self.tool_calls`, `self.accumulated_text` is updated, and `self.on_tool_call` is invoked.
3. If `raw_token` is a string, it is passed to `_sanitize` to normalize Unicode and strip control characters.
4. The sanitized token is passed to `self.printer.process_token(token)`.
5. The result is routed via `self.handler.process_token_chain(processed_token)`, which returns `display_to_user`, `content`, and `is_tool_call`.
6. If `is_tool_call` is true, the content is accumulated into `self.accumulated_text` and `self.on_tool_call` is invoked, but it is *not* displayed.
7. If `display_to_user` is true, `_display_and_relay` is called, which updates `self.accumulated_text`, calls `func.out` for immediate display, and feeds the content to `self.speech_bridge`.
8. After the loop, any remaining data is processed via `self.printer.flush()` and routed through the handler one last time.
9. Finally, `self.speech_bridge.flush()` is called, and a `StreamResult` is returned.

### Handling Interruption
1. If a `KeyboardInterrupt` occurs during iteration, `self.speech_bridge.abort()` is called, and a `StreamResult` with `interrupted=True` is returned immediately.

## Changing it
### Modifying Token Sanitization Rules
1. Locate the `_sanitize` method in `src/ai/services/stream_orchestrator.py`.
2. Adjust the regular expression `r'[\x00-\x08\x0b-\x1f\x7f-\x9f]'` to include or exclude specific control characters.
3. If Unicode normalization behavior needs changing, modify the call to `unicodedata.normalize('NFKC', token)`.

### Altering Tool Call Handling Logic
1. Modify the logic within the `run` method where `is_tool_call` is checked (Step 3).
2. If tool calls should *not* be accumulated into `self.accumulated_text`, remove the line `self.accumulated_text += content` in the `if is_tool_call:` block.
3. If tool calls should bypass the `on_tool_call` callback, remove the corresponding invocation.

## Contracts & pitfalls
- `self.accumulated_text` must be populated even for native dictionary tool calls to prevent downstream errors (e.g., 400 InvalidArgument).
- If `self.on_tool_call` is provided, it must be capable of handling both raw dictionary tokens and string content passed during streaming.
- The `_display_and_relay` method relies on `self.started_response` being set to `True` before any content is processed to ensure voice/output systems are initialized correctly.
- The `self.printer.flush()` call must be present to ensure buffered output is processed after the main stream iteration completes.

## Configuration
No configuration.
