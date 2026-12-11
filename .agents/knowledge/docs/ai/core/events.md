# Events (`src/ai/core/events.py`)

This class manages the system's event lifecycle, allowing components to register listeners and trigger notifications across the AI system.

## Look here to
- How do I signal the main loop to stop execution?
- Where do I add a new callback function for a specific system event?
- How can I check if a command is currently running within the system?
- What is the mechanism for broadcasting data when an event fires?

## Not here
- System initialization logic: Handled in `__init__.py` ([__init__.md](/__init__.md)).
- Specific event definitions: Event names are strings passed to `trigger` and `add_event`.

## How it works
### Triggering an event
1. Call `trigger(event_name, data)` with the desired `event_name` and optional `data`.
2. The system checks if `event_name` exists in `self.events`.
3. If it exists, the method iterates over all registered `listener` functions for that event.
4. Each `listener` is called, passing the provided `data`.

### Registering an event listener
1. Call `add_event(event_name, listener)` to associate a function with an event name.
2. Internally, `_register_event` ensures the `event_name` exists in `self.events` before appending the `listener`.

## Changing it
### Adding a new system event type
1. Define the new event name string.
2. Call `add_event(new_event_name, handler_function)` from the component that needs to listen.
3. Ensure any component that needs to react to this event calls `trigger(new_event_name, data)` when the event occurs.

## Contracts & pitfalls
- Listeners passed to `add_event` must be callable functions that accept one argument (the event data).
- The `trigger` method executes all listeners synchronously; blocking listeners will halt the event propagation.
- `running_command` flag must be explicitly set to `False` after a command completes to prevent stale state.

## Configuration
No configuration.
