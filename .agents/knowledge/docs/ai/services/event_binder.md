# EventBinder (`ai/services/event_binder.py`)

This file is responsible for establishing the connections between core application events (like chat messages being sent or output being requested) and the specific callback functions provided by the system components.

## Look here to
- How do I register a listener for when a chat message is sent?
- Where do I hook into the LLM stream completion event?
- How can I ensure the LLM event binding only happens if the LLM object is present?

## Not here
- The definition of the `Chat` event constants (e.g., `chat.EVENT_CHAT_SENT`): defined in [ai/chat/chat.md](/ai/chat/chat.md).
- The implementation details of the `BaseModel` or `Chat` classes: defined in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md) and [ai/chat/chat.md](/ai/chat/chat.md).

## How it works
### Binding Core Chat Events
1. `EventBinder.bind_core_events` is called, receiving `chat`, `llm`, and three callback functions.
2. The `chat` instance has `start_chat_callback` registered for `chat.EVENT_CHAT_SENT`.
3. The `chat` instance has `output_requested_callback` registered for `chat.EVENT_OUTPUT_REQUESTED`.
4. If `llm` is truthy, the `llm` instance has `llm_stream_finished_callback` registered for `BaseModel.STREAMING_FINISHED_EVENT`.

## Changing it
### Adding a new event listener
1. Call `EventBinder.bind_core_events` with the new callback function.
2. If the new event belongs to the `Chat` component, use `chat.add_event` with the appropriate `chat.EVENT_*` constant.
3. If the new event belongs to the LLM, use `llm.add_event` with the appropriate `BaseModel.EVENT_*` constant.

## Contracts & pitfalls
- The `llm` object must be passed as a valid `BaseModel` instance for the LLM event binding to occur.
- The `Chat` object must implement `add_event` to correctly register listeners for `chat.EVENT_CHAT_SENT` and `chat.EVENT_OUTPUT_REQUESTED`.
- The `BaseModel` must expose `STREAMING_FINISHED_EVENT` for the LLM event binding to function.

## Configuration
No configuration.
