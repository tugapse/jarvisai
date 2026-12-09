# Agent Router (`src/ai/modules/server/routers/agent.py`)

This file defines the FastAPI router endpoints for managing agent runs, pipelines, tasks, and attached CLI sessions via API.

## Look here to
- How do I start a new agent run and stream its events?
- Where can I find the list of available pipelines or tools for an agent?
- How do I handle permission requests (like TOTP) for a running agent or attached session?
- What endpoints are available for interacting with sessions attached from a local CLI?
- How is the state of the agent service accessed within the request context?
- How do I manage the file system operations (mkdir) through the API?

## Not here
- The core logic for running an agent or managing sessions: found in [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md) and [ai/modules/server/services/attached_sessions.md](/ai/modules/server/services/attached_sessions.md).
- Authentication requirements for routes: defined in [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).
- The definition of available tools: provided by [ai/agents/agent_orchestrator.md](/ai/agents/agent_orchestrator.md).

## How it works
### Starting a Run
1. Client calls `POST /runs` with `AgentRunRequest`.
2. `_service(request)` retrieves `AgentRunService`.
3. `service.start` is called in a thread via `asyncio.to_thread` using payload details.
4. If successful, `_audit` logs the run start.
5. `StreamingResponse` is returned using `_stream(run, 0)` to stream SSE events.

### Replaying Run Events
1. Client calls `GET /runs/{run_id}/events` with an optional `after` sequence number.
2. `_service(request).get` retrieves the run object.
3. `StreamingResponse` is returned using `_stream(run, after)` to stream events greater than `after`.

### CLI Session Attachment
1. CLI calls `POST /attached` with `AttachRequest`.
2. `_cli_hub(request)` verifies the caller is the local CLI device.
3. `_cli_hub(request).register` is called to attach the session.
4. `_audit` logs the attachment.

### CLI Session Event Streaming
1. Client calls `GET /attached/{attach_id}/events` with optional `after`.
2. `_hub(request).get` retrieves the session object.
3. `StreamingResponse` is returned using `_stream(session, after)` to stream events until detachment.

## Changing it
### Modifying Agent Run Parameters
1. Update the `AgentRunRequest` Pydantic model if new parameters are needed.
2. Update the call to `service.start` within `start_run` to accept the new parameter.
3. Update the `_audit` call in `start_run` to log the new parameter if necessary.

### Changing Pipeline Saving Logic
1. Modify the `pipelines.save` function within [ai/modules/server/services/pipelines.md](/ai/modules/server/services/pipelines.md).
2. Ensure `_tools` is called in `save_pipeline` to get the current known tools for validation.
3. Update the `_audit` call in `save_pipeline` if the source tracking needs refinement.

## Contracts & pitfalls
- Routes require a paired device, enforced by the dependency `Depends(require_device)` on the router.
- `POST /runs` returns a `StreamingResponse` which must be consumed to see the run progress; closing the stream does not stop the run.
- `GET /runs/{run_id}/events` and `GET /attached/{attach_id}/events` stream until a terminal event (`[DONE]`) or disconnection, respectively.
- `POST /runs/{run_id}/permission` relies on `request.app.state.auth` to handle rate limiting failures (401).
- `POST /attached/{attach_id}/message` will return 409 if the session is currently running a turn.

## Configuration
No configuration.
