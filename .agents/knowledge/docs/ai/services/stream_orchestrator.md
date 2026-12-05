# StreamOrchestrator (`src/ai/services/stream_orchestrator.py`)

This file manages the entire lifecycle of processing a token stream from an AI model, handling sanitization, routing to UI/Tool handlers, and coordinating output via voice and console.

## Look here to
- How to modify the token sanitization logic to handle different character sets.
- Where to inject a custom callback when a tool call is detected during streaming.
- How to change the behavior when the stream is interrupted by a `KeyboardInterrupt`.
- How to ensure the final buffered output is processed after the main stream loop finishes.

## Not here
- The specific logic for UI/Tool routing: handled by `handler_manager` ([ai/services/stream_orchestrator.md]).
- The implementation details of voice interaction: handled by `SpeechBridge` ([ai/modules/voice/speech_bridge.md]).
- The console output formatting logic: handled by `OutputPrinter` ([ai/extras/output_printer.md]).

## How it works
### Processing a full token stream
1. The `run` method iterates over tokens from the `stream_generator`.
2. If the token is a `dict`, it is treated as a native tool call, appended to `self.tool_calls`, and `self.accumulated_text` is updated. If `on_tool_call` is set, it is invoked.
3. If the token is a string, it is passed to `_sanitize` to normalize Unicode and remove control characters.
4. The sanitized token is passed to `self.printer.process_token`. If this returns `None`, the token is skipped.
5. `self.handler.process_token_chain` determines if the token should be displayed (`display_to_user`) or if it represents a silent tool call (`is_tool_call`).
6. If `is_tool_call` is true, the content is accumulated into `self.accumulated_text` and `on_tool_call` is invoked, but display is suppressed.
7. If `display_to_user` is true, `_display_and_relay` is called, which updates `self.accumulated_text`, prints via `func.out`, and feeds the content to `self.speech_bridge`.
8. After the loop, any remaining output is flushed via `self.printer.flush()` and processed through the handler logic.
9. Finally, `self.speech_bridge.flush()` is called before returning the `StreamResult`.

### Handling Interruption
1. If a `KeyboardInterrupt` occurs during the stream iteration, the `except` block catches it, calls `self.speech_bridge.abort()`, and returns a `StreamResult` with `interrupted=True`.

## Changing it
### Modifying token sanitization rules
1. Locate `_sanitize` method in `src/ai/services/stream_orchestrator.py`.
2. Adjust the regular expression `r'[\x00-\x08\x0b-\x1f\x7f-\x9f]'` to include or exclude specific control characters.
3. If Unicode normalization behavior needs changing, modify the `unicodedata.normalize` call.

### Changing how tool calls are handled during streaming
1. Modify the logic block checking `if isinstance(raw_token, dict)` within `run` to alter how `self.tool_calls` or `self.accumulated_text` are updated for native tool calls.
2. If the tool call processing needs to trigger a different side effect, update the invocation of `self.on_tool_call(raw_token)`.

## Contracts & pitfalls
- `self.accumulated_text` must be populated even for tool calls to prevent downstream errors (e.g., "400 InvalidArgument error").
- The `_display_and_relay` method sets `self.started_response = True` on the first call; subsequent calls rely on this state.
- The `run` method relies on `self.printer.flush()` existing if the printer object supports it.
- The `StreamResult` must be correctly populated upon `KeyboardInterrupt` to signal the interruption state.

## Configuration
No configuration.
