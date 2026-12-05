# ServerLink (`src/ai/agents/chat_ui/server_link.py`)

This file manages the bidirectional connection between an active AI agent chat session and a local JARVIS server, allowing the web client to observe and control the session live.

## Look here to
- How to initiate a connection to the local server using `ServerLink.connect`.
- What happens when the connection to the server is lost or the server restarts.
- How to queue an event from the agent to be pushed to the server for the web client.
- Where to find the configuration setting `AGENT_SHARE_SESSION`.
- How to update the session information (like `pipeline` or `model`) on the remote server.

## Not here
- The definition of `ServerControl` or `LocalServerFinder`: these are found in [ai/services/server_control.py](/ai/services/server_control.md) and [ai/services/local_server.py](/ai/services/local_server.md).
- The specific structure of the commands received from the server: these are processed via the `on_command` callback provided during initialization.
- The implementation details of JSON serialization: the helper function `jsonable` handles this locally.

## How it works
### Establishing Connection
1. `ServerLink.connect` iterates through servers found by `LocalServerFinder`.
2. For each server, it creates a `ServerControl` instance and checks for a token.
3. If a token exists, a `ServerLink` is instantiated and `_register()` is called.
4. `_register()` attempts a POST to `/attached` to get an `attach_id`. If successful, `_registered` is set, and `start()` is called.
5. If no server is found or registration fails, `None` is returned.

### Pushing Events to Server
1. `start()` launches two background threads: `_push_loop` and `_inbox_loop`.
2. `_push_loop` waits for `PUSH_INTERVAL` or until events are available or `HEARTBEAT` time passes.
3. If registered, it calls `_flush()`.
4. `_flush()` calls `_drain()` to collect queued events from `_events`, merging consecutive "token" events.
5. `_flush()` sends the batch of events via POST to `/attached/{attach_id}/events`.
6. If the push fails, `_lost()` is called, which may clear registration and wait for a retry period (`RETRY`).

### Receiving Commands from Server
1. `_inbox_loop` continuously attempts to GET from `/attached/{attach_id}/inbox` with a long-poll wait of `INBOX_WAIT`.
2. If successful, it iterates over the returned commands and executes the user-provided `on_command(command)`.
3. If the GET request fails, `_lost()` is called, which handles retries or deregistration if the server is gone.

## Changing it
### Adjusting Push/Poll Timing
1. Modify `PUSH_INTERVAL` to change the frequency of event pushes.
2. Modify `HEARTBEAT` to change how often a push occurs even when no events are queued.
3. Modify `INBOX_WAIT` to change the long-poll duration for receiving server commands.
4. Modify `RETRY` to change the backoff time after a server communication failure.

### Changing Event Batching Logic
1. Modify `MAX_BATCH` to change the maximum number of events sent in a single batch.
2. Adjust the logic within `_drain()` to change how consecutive "token" events are merged (e.g., change the condition `if event.get("type") == "token" and batch and batch[-1].get("type") == "token"`).

## Contracts & pitfalls
- The connection is designed to be resilient: if the server is unavailable, the chat continues locally, and the link attempts to re-register automatically.
- `_lost()` handles "not found" errors by clearing `attach_id` and `_registered`, allowing the push loop to attempt re-registration.
- The `emit` method is thread-safe and non-blocking, relying on `queue.Queue`.
- `update()` spawns a new thread to send PATCH requests; this thread handles server disconnection via `_lost()`.
- The `_call` method uses `protected=True` when calling the server API, implying internal server state management is assumed.

## Configuration
AGENT_SHARE_SESSION: Controls whether the chat is shared with the local server. Default is True.
