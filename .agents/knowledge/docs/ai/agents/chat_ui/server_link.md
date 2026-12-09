# ServerLink (`src/ai/agents/chat_ui/server_link.py`)

This file manages the persistent, bidirectional connection between an active AI agent chat session and a local JARVIS server instance, allowing the web client to observe and control the session live.

## Look here to
- How to initiate a connection to the local server if one is available?
- What happens when the connection to the JARVIS server is lost or the server restarts?
- How to ensure chat events are batched correctly before being sent to the server?
- Where is the logic to update the server about changes to the session, pipeline, or model?
- How to check if session sharing is enabled via configuration?

## Not here
- The definition of the `ServerControl` object: see [ai/services/server_control.md](/ai/services/server_control.md).
- The discovery of available local servers: see [ai/services/local_server.md](/ai/services/local_server.md).
- The configuration structure for session sharing: see [ai/config.md](/ai/config.md).

## How it works
### Initializing and Connecting
1. `ServerLink.connect` iterates through servers found by `LocalServerFinder().servers()`.
2. For each server, it creates a `ServerControl` and attempts to instantiate `ServerLink`.
3. If `link._register()` returns true, the link is successfully connected, and `link.start()` is called to begin background loops.

### Pushing Events to Server
1. The `_push_loop` runs periodically, waiting for `PUSH_INTERVAL` (0.2s) or until `HEARTBEAT` (10.0s) elapses if events are present.
2. If registered, it calls `_flush()`.
3. `_flush()` calls `_drain()` to gather events from `self._events` queue, merging consecutive "token" events into one batch up to `MAX_BATCH` (400).
4. `_flush()` sends the batch via `self._call("POST", "/attached/{attach_id}/events", ...)` to the server.
5. If the push fails, `_lost()` is called, which handles server disappearance by clearing registration and allowing a retry after `RETRY` (5.0s).

### Receiving Commands from Server
1. The `_inbox_loop` runs continuously, waiting for commands from the server using `self._call("GET", "/attached/{attach_id}/inbox?wait={INBOX_WAIT}", ...)`.
2. If commands are received, they are iterated over, and `self.on_command(command)` is executed for each.
3. If the inbox call fails, `_lost()` is called, which handles server disappearance by clearing registration and allowing a retry after `RETRY` (5.0s).

### Updating Session State
1. `update(**changes)` is called when session parameters change.
2. It checks if an `attach_id` exists and if changes were provided.
3. A new thread is spawned to execute `send()`, which calls `self._call("PATCH", f"/attached/{attach_id}", changes)`.
4. If the patch fails, `_lost()` is called.

## Changing it
### Adjusting Push/Poll Timing
1. Modify `PUSH_INTERVAL`, `HEARTBEAT`, or `INBOX_WAIT` constants at the top of the file.
2. If the server expiration time needs changing, update the `HEARTBEAT` constant, as the server expires at 30 seconds.

### Changing Event Batching Limits
1. Modify `MAX_BATCH` to change the maximum number of events sent in a single batch.
2. If token merging logic needs refinement, modify the conditional logic inside `_drain()`.

## Contracts & pitfalls
- Failure to connect (`_register` returns False) results in the push loop pausing for `RETRY` (5.0s) before attempting to re-register.
- If the server returns "not found" during a request, the link assumes the server restarted or expired, clears `self.attach_id`, and allows the push loop to re-register.
- The `emit` method is thread-safe and non-blocking, relying on `queue.Queue`.
- The `update` method spawns a new thread for sending patches; this thread handles its own failure via `_lost()`.
- `jsonable` must be used when queuing events to ensure data integrity for JSON serialization.

## Configuration
AGENT_SHARE_SESSION: Controls whether the chat is shared with the local server. Default is True.
