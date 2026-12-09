# AttachedSession (`src/ai/modules/server/services/attached_sessions.py`)

This file manages the state and communication channels for agent sessions running interactively via a CLI attachment, allowing a web client to monitor and drive the session remotely.

## Look here to
- How to register a new CLI session attachment using `AttachedSessionHub.register`.
- Where to find the current event log and state of an attached session using `AttachedSessionHub.list`.
- How to push events from the CLI to the server, ensuring event sequencing and TTL updates (`AttachedSessionHub.push`).
- How the web client polls for commands waiting for CLI input (`AttachedSessionHub.take_inbox`).
- What conditions must be met before the web client can send a message to a busy session (`AttachedSessionHub.send_message`).
- How to approve or deny a permission request from the web client, including TOTP validation (`AttachedSessionHub.answer_permission`).

## Not here
- The core logic for starting a new agent run, which is handled by the agent run service ([ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md)).
- The definition of the `AgentApiError` class, which is imported from ([ai/modules/server/services/agent_runs.py](/ai/modules/server/services/agent_runs.md)).
- The definition of the `totp` guard used for authentication, which is passed into `AttachedSessionHub`.

## How it works
### Registering a new session
1. Call `AttachedSessionHub.register` with `session_id` and `cwd`.
2. A new `AttachedSession` instance is created, recording the start time (`self.started`).
3. The session is stored in `self._sessions` under a unique `attach_id`.

### Pushing CLI events
1. Call `AttachedSessionHub.push` with the `attach_id` and a list of `events`.
2. `session.last_seen` is updated (heartbeat).
3. For each event, `session.put` is called:
    a. The event is assigned the next sequence number (`seq`).
    b. State is updated: `busy` is set based on event `type` ("user" sets to True, "done" sets to False).
    c. Permissions are tracked in `self.pending` if the event is "permission".
    d. The event is appended to `self.events`, dropping the oldest if `MAX_EVENTS` is exceeded.
4. The final `session.last_seq` is returned.

### Web client polling for commands
1. Call `AttachedSessionHub.take_inbox` with `attach_id` and `wait`.
2. `session.last_seen` is updated (heartbeat).
3. `session.take` is called, which blocks on `self._cond` until an item appears in `self.inbox` or the timeout (`INBOX_WAIT_MAX`) is reached.
4. The retrieved commands are returned, and `self.inbox` is cleared.

### Web client sending a message
1. Call `AttachedSessionHub.send_message` with `attach_id` and `text`.
2. The session is checked for `session.busy`; if true, an `AgentApiError(409)` is raised.
3. `session.busy` is set to True.
4. A "message" event is sent to the session's inbox via `session.send`.

## Changing it
### Adjusting session timeout
1. Modify the constant `ATTACH_TTL` in `src/ai/modules/server/services/attached_sessions.py`.
2. This affects how often `AttachedSessionHub._prune` removes sessions that haven't been seen recently.

### Changing event log capacity
1. Modify the constant `MAX_EVENTS` in `src/ai/modules/server/services/attached_sessions.py`.
2. This controls the maximum number of events stored in `AttachedSession.events` before older events are dropped.

### Modifying permission decision logic
1. Change the logic within `AttachedSessionHub.answer_permission` to alter how `decision` is processed.
2. If TOTP validation needs to be bypassed or altered, the `self.totp` check must be modified or bypassed.

## Contracts & pitfalls
- The session is considered "busy" if the last received event was of type "user" and has not yet received a "done" event.
- If `session.busy` is true, `AttachedSessionHub.send_message` will raise `AgentApiError(409)`.
- Events pushed via `AttachedSessionHub.push` must be valid dictionaries containing a "type" key; otherwise, they are skipped.
- The session expires if `now - s.last_seen > ATTACH_TTL` during any call to `get`, `list`, or `is_attached`.
- The `AttachedSession.take` method uses `INBOX_WAIT_MAX` as an upper bound on the wait time.

## Configuration
No configuration.
