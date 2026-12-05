# AttachedSession (`ai/modules/server/services/attached_sessions.py`)

This file manages the state and communication for agent sessions running in a separate CLI process, allowing a web client to monitor and interact with them remotely.

## Look here to
- How to register a new CLI session attachment using `register`.
- Where to find the current state (busy status, sequence numbers) of an attached session via `info`.
- How to push a batch of events from the CLI to the server using `push`.
- How the server waits for commands from the CLI via `take_inbox`.
- What triggers the automatic expiration of an attachment after `ATTACH_TTL` seconds.
- How to handle permission responses from the web client using `answer_permission`.

## Not here
- The core logic for starting a run when an attachment is active: this is handled by `AgentRunService.start` ([ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md)).
- The definition of the event shapes or the structure of the CLI's initial registration data.
- The implementation details of the TOTP verification logic, which is external to this module.

## How it works
### Registering a new session
1. Call `AttachedSessionHub.register` with `session_id` and `cwd`.
2. A new `AttachedSession` instance is created, recording the start time (`self.started`).
3. The session is added to `self._sessions` under a unique `attach_id`.

### Pushing CLI events (Heartbeat/Updates)
1. Call `AttachedSessionHub.push` with an `attach_id` and a list of `events`.
2. `session.last_seen` is updated to the current time.
3. For each event, `session.put` is called:
    a. The event is assigned a sequence number (`seq`) based on `self.last_seq + 1`.
    b. If the event is "user", `self.busy` is set to `True` and `self.turn_seq` is updated.
    c. If the event is "done", `self.busy` is set to `False` and `self.pending` is cleared.
    d. If the event is "permission", it is tracked in `self.pending`.
    e. The event is appended to `self.events`, subject to the `MAX_EVENTS` limit (oldest events are dropped, and `self.first_seq` is adjusted).
4. The final `session.last_seq` is returned.

### Web client polling for commands
1. Call `AttachedSessionHub.take_inbox` with an `attach_id` and a `wait` time.
2. `session.last_seen` is updated.
3. `session.take` is called, which waits on `self._cond` until the `self.inbox` is non-empty or the timeout expires.
4. The contents of `self.inbox` are returned, and the inbox is cleared.

## Changing it
### Adjusting the event history size
1. Modify the `MAX_EVENTS` constant at the top of the file.
2. If the change affects how sequence numbers are calculated, review `AttachedSession.put` to ensure `self.first_seq` adjustment logic remains correct.

### Changing the session expiration timeout
1. Modify the `ATTACH_TTL` constant.
2. If the TTL change requires different pruning logic, review `AttachedSessionHub._prune` to ensure it uses the new constant correctly.

## Contracts & pitfalls
- `AttachedSession.put` must be called with events that have a `type` field; otherwise, they are skipped.
- `AttachedSession.take` relies on `self._cond` being notified by `put` or `send` to wake up from the wait.
- `AttachedSessionHub.push` enforces a hard limit of `MAX_BATCH` events per call, raising `AgentApiError(413)` if exceeded.
- When using `answer_permission`, if the tool requires TOTP (`needs_totp` is true), the caller *must* provide a valid `totp` string, or `AgentApiError(401)` will be raised.
- The session's `busy` state is controlled by the CLI events ("user" sets it to True, "done" sets it to False); the web client must respect this state when calling `send_message`.

## Configuration
No configuration.
