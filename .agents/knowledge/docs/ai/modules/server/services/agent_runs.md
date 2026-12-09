# AgentRuns (`src/ai/modules/server/services/agent_runs.py`)

This file manages the lifecycle, state, and execution of individual agent runs driven by a web client interface, handling session persistence, permission gating, and task execution.

## Look here to
- How to start a new agent run, including specifying a task or prompt.
- Where to find the list of available pipelines and their configurations.
- How to resolve or create a working directory (`cwd`) for a run, respecting filesystem boundaries.
- How to process a user permission decision (yes/no/always) for a tool execution.
- How to list currently active or recently finished agent runs.
- How to compact an existing session instead of starting a new turn.

## Not here
- The definition of individual agent tools or their logic ([ai/tools/__init__.md](/ai/tools/__init__.md)).
- The core logic for LLM interaction or model loading ([ai/modules/server/brain_hub.md](/ai/modules/server/brain_hub.md)).
- The structure of a single agent event or token ([ai/agents/agent_io.py](/ai/agents/agent_io.md)).
- The mechanism for saving and loading conversation transcripts ([ai/agents/session_manager.py](/ai/agents/session_manager.md)).

## How it works
### Starting a Run
1. Call `AgentRunService.start()` with parameters (prompt, task, model, etc.).
2. The service validates inputs, checks for existing sessions, and acquires the global lock (`self._lock`).
3. If a model is specified, it attempts to load/claim it via `self.brain_hub.get_brain()`, respecting `on_busy` policies.
4. If successful, it calls `_build_run()` to create an `AgentRun` instance, setting up its orchestrator using `WebAgentIO`.
5. The run is added to `self.runs`.
6. A new daemon thread is started, executing either `_run` (for a turn) or `_compact` (for session compaction).

### Running a Turn (`_run`)
1. `_run` sets up the fallback reporter via `set_fallback_notifier(_fallback_reporter(run))`.
2. It enters the `project_root(workdir)` context, ensuring file operations are scoped to the run's directory.
3. `run.orchestrator.run_loop(user_prompt=text, session_id=run.session_id)` executes the agent logic.
4. Upon completion, the run logs a `"done"` event with the reason/message.
5. The `finally` block ensures `run.orchestrator.close()` is called, and the run is marked as finished, triggering cleanup in `AgentRunService`.

### Compacting a Session (`_compact`)
1. `_compact` sets up the fallback reporter.
2. It enters the `project_root(workdir)` context.
3. `run.orchestrator.compact_session(run.session_id)` is called to consolidate context and memory.
4. The run logs a `"message"` event detailing the compaction report, followed by a `"done"` event with reason `"compacted"`.
5. The `finally` block handles closing the orchestrator and marking the run as finished.

## Changing it
### Modifying Run Limits
1. Change the `DEFAULT_MAX_RUNS` constant or modify the logic within `AgentRunService.max_runs()` to use a different default.
2. Update the `SERVER_AGENT_MAX_RUNS` setting in `ai/config.md` if you want to control it via configuration.

### Changing Permission Timeout
1. Modify the `PERMISSION_TIMEOUT` constant at the top of the file.
2. This affects how long `WebAgentIO.request_permission` waits for an external decision.

### Altering Run Retention Policy
1. Adjust `RETAIN_FINISHED_SECONDS` or `RETAIN_FINISHED_RUNS` constants.
2. This changes the behavior of `AgentRunService._prune()`, which cleans up old runs.

## Contracts & pitfalls
- The `AgentRun` log is append-only; closing a stream does not stop the run; only a `cancel()` call does.
- Tools gated by TOTP rely on `self.totp.verify(totp)` succeeding; failure results in a 401 error, keeping the request open.
- `WebAgentIO.request_permission` blocks for `PERMISSION_TIMEOUT` seconds; if no answer is received, it logs a timeout denial.
- `AgentRunService.start()` requires that if `session_id` is provided, no other active run can share that session ID.
- File operations within a run are strictly scoped to the run's working directory via `project_root(workdir)` to prevent cross-run contamination.

## Configuration
SERVER_AGENT_MAX_RUNS: Controls the maximum number of concurrent agent runs. Default is 2.
SERVER_TOTP_ENABLED: Boolean flag controlling whether TOTP approval is required for certain tools. Default is False.
SERVER_TOTP_TOOLS: List of tool names that require TOTP approval when `SERVER_TOTP_ENABLED` is true. Default is ["execute_command", "delete_file"].
SERVER_AGENT_WORKDIR: Specifies the default root folder for agent runs. If unset, it defaults to a system location.
