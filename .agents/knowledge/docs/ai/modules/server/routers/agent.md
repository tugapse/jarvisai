# Agent Router (`ai/modules/server/routers/agent.py`)

This file defines the FastAPI router for all agent-related API endpoints, covering pipeline management, agent run execution (streaming), workspace file system operations, and CLI session attachment.

## Look here to
- How to start a new agent run and stream its events via SSE.
- Where to find the list of available pipelines or tools for an agent.
- How to save or create a new pipeline definition.
- How to attach a running agent session from a local CLI tool.
- What the structure of the `AgentRunRequest` payload is for starting a run.
- How to replay past agent run events using a `run_id`.

## Not here
- The core logic for executing an agent run: found in [ai/modules/server/services/agent_runs.md].
- The definition of authentication requirements for routes: found in [ai/modules/server/routers/auth.md].
- The specific structure of pipeline content: defined in `PipelineContent` and `PipelineCreate` models here, but logic is in [ai/modules/server/services/pipelines.md].
- The implementation details of the attached session hub: found in [ai/modules/server/services/attached_sessions.md].

## How it works
### Starting an Agent Run
1. Client calls `POST /api/v1/agent/runs` with `AgentRunRequest`.
2. `_service(request).start` is called in a thread via `asyncio.to_thread` to execute the run.
3. If successful, `_audit` logs the run details.
4. `StreamingResponse(_stream(run, 0), ...)` is returned, initiating the SSE stream.
5. `_stream` loops, calling `run.events_after` to fetch events, yielding them via `_sse`, and inserting a heartbeat ping if idle for `HEARTBEAT_SECONDS`.
6. The stream terminates by yielding `data: [DONE]\n\n`.

### Replaying Run Events
1. Client calls `GET /api/v1/agent/runs/{run_id}/events?after=<seq>`.
2. `_service(request).get` retrieves the run object.
3. `StreamingResponse(_stream(run, after), ...)` is returned, which streams events starting after the provided sequence number.

### CLI Session Attachment
1. CLI calls `POST /api/v1/agent/attached` with `AttachRequest`.
2. `_cli_hub(request).register` is called via `_call` to register the session.
3. `_audit` logs the attachment.
4. For receiving commands, the client polls `GET /api/v1/agent/attached/{attach_id}/inbox` which uses `hub.take_inbox` to long-poll commands.

## Changing it
### Modifying Agent Run Start Parameters
1. Update the `AgentRunRequest` model if new parameters are required for starting a run.
2. Update the call to `service.start` within `start_run` to accept the new parameters.
3. Update the `_audit` call in `start_run` to log the new parameter if necessary.

### Changing Pipeline Saving Logic
1. Modify the `PipelineContent` or `PipelineCreate` models if the structure of pipeline data changes.
2. Update the call to `pipelines.save` or `pipelines.create` within `save_pipeline` or `create_pipeline` to handle new data structures.
3. Ensure the `_tools` function correctly gathers the necessary tool names for validation in both endpoints.

## Contracts & pitfalls
- The `require_device` dependency must be correctly configured in [ai/modules/server/routers/auth.md] for all routes to function.
- When deleting a pipeline via `DELETE /pipelines/{name}`, the code explicitly checks if `service.busy` and `service.current.pipeline == name` to prevent deletion while in use (returns 409).
- The SSE stream for runs (`_stream`) relies on `HEARTBEAT_SECONDS` (5) to keep proxies open; failure to yield a ping will cause premature disconnection.
- The CLI attachment routes (`_cli_hub`) enforce that only the local CLI device (`LOCAL_DEVICE_ID`) can call them, returning 403 otherwise.

## Configuration
No configuration.
