# Events (`src/ai/core/events.py`)

This class manages the system's event lifecycle, allowing components to register listeners and trigger named events across the AI system.

## Look here to
- How to signal the main event loop to stop execution?
- Where should I register a new event type for my component?
- How do I ensure a listener is removed correctly from an event stream?
- What is the mechanism for broadcasting data when an event fires?

## Not here
- The definition of the event loop itself (this class only provides the hooks).
- The specific logic for how listeners are executed (the `listener` function must be defined elsewhere).

## How it works
### Triggering an event
1. A component calls `trigger(event_name, data)`.
2. The system checks if `event_name` exists in `self.events`.
3. If present, the method iterates over all registered `listener` functions for that event.
4. Each `listener` is called, passing the provided `data`.

### Registering an event
1. A component calls `add_event(event_name, listener)`.
2. `_register_event(event_name)` ensures the event name exists in `self.events` with an empty list if it's new.
3. The `listener` function is appended to the list associated with `event_name`.

## Changing it
### Adding a new event type
1. Call `_register_event(new_event_name)` or use `add_event` to initialize the event name in `self.events`.
2. Components must use `trigger(new_event_name, data)` to broadcast the event.
3. Components must use `add_event(new_event_name, listener)` to subscribe to it.

## Contracts & pitfalls
- Listeners passed to `add_event` must be callable functions.
- The `trigger` method iterates over a copy of the listeners if modifications are made during iteration (though the current implementation does not explicitly guard against this, listeners should not modify the listener list while being triggered).
- The `remove_event` method requires the exact `listener` function object that was originally added.

## Configuration
No configuration.
