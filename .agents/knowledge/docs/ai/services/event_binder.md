# EventBinder (`ai/services/event_binder.py`)

This file is responsible for establishing the connections between core application events (like chat sending or output requests) and the specific callback functions provided by the user or system.

## Look here to
- How do I register a listener for when a chat message is sent?
- Where do I hook into the LLM stream completion event?
- How is the `EventBinder` initialized and used to connect components?
- What are the specific event names used for chat lifecycle events?

## Not here
- The definition of the `Chat` event system: see [ai/chat/chat.md](/ai/chat/chat.md).
- The implementation details of the `BaseModel` LLM: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The definition of the event names themselves: these are attributes on the `Chat` class.

## How it works
### Binding Core Chat Events
1. `EventBinder.bind_core_events` is called, receiving `chat`, `llm`, and three callback functions.
2. The `chat` instance is configured to trigger `start_chat_callback` when `chat.EVENT_CHAT_SENT` occurs.
3. The `chat` instance is configured to trigger `output_requested_callback` when `chat.EVENT_OUTPUT_REQUESTED` occurs.
4. If `llm` is not None, the `llm` instance is configured to trigger `llm_stream_finished_callback` when `BaseModel.STREAMING_FINISHED_EVENT` occurs.

## Changing it
### Adding a new event listener for the Chat object
1. Call `EventBinder.bind_core_events` with the new callback function.
2. Use `chat.add_event` within the calling scope to register the new listener for the desired `chat.EVENT_*` event name.

### Hooking into a new LLM event
1. Ensure the `BaseModel` instance passed to `bind_core_events` has the new event defined.
2. Call `EventBinder.bind_core_events` and pass the new callback function as the `llm_stream_finished_callback` argument.

## Contracts & pitfalls
- The `llm` object must be truthy (`if llm:`) for the LLM event binding to occur.
- The callbacks passed (`start_chat_callback`, etc.) must conform to the expected signature for the respective events.
- The `Chat` object must implement `add_event` correctly for the event names used (`chat.EVENT_CHAT_SENT`, etc.).

## Configuration
No configuration.
