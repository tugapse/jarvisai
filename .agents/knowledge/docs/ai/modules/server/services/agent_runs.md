# AgentRuns (`ai/modules/server/services/agent_runs.py`)

This file manages the lifecycle of individual agent execution sessions driven by a web client, handling state, I/O, and resource control within the server environment.

## Look here to
- How to start a new agent run, specifying a prompt, pipeline, or task?
- Where is the state of a currently running agent session stored and accessed?
- How to implement or modify the permission flow for tools requiring user approval?
- What are the constraints on the working directory for an agent run?
- How to list available pipelines or tasks for starting a new run?
- How to handle the server's model being busy during a new run request?

## Not here
- The definition of an individual agent or tool logic: found in [ai/agents/agent.md](/ai/agents/agent.md).
- The core logic for reading pipeline definitions: found in [ai/services/directory_manager.py](/ai/services/directory_manager.md).
- The mechanism for managing saved sessions: found in [ai/agents/session_manager.md](/ai/agents/session_manager.md).
- The definition of agent events and I/O interfaces: found in [ai/agents/agent_io.md](/ai/agents/agent_io.md).

## How it works
### Starting a New Agent Run
1. `AgentRunService.start()` is called with input parameters (prompt, pipeline, task, etc.).
2. Input validation occurs, checking for existing sessions and ensuring the pipeline exists via `list_pipelines()`.
3. The service acquires a lock (`self._lock`) and checks if `self.busy` is true or if knowledge building is active.
4. If a model is specified, `brain_hub.get_brain()` is called under the hub lock, applying `on_busy` logic (defaulting to `ON_BUSY_WAIT`).
5. If a model is loaded, `self.brain_hub.agent_running` is set to `True`.
6. `_build_run()` creates an `AgentRun` instance, sets up the `WebAgentIO` interface, and initializes the orchestrator using `build_orchestrator`.
7. The `AgentRun` is assigned to `self.current`.
8. A new daemon thread is started, executing `_run(run, text, workdir)`.

### Agent Run Execution Flow
1. The `_run` method changes the current working directory (`os.chdir`) to the run's `workdir` and sets `tool_base.PROJECT_ROOT` to this directory.
2. `run.orchestrator.run_loop(user_prompt=text, session_id=run.session_id)` executes the agent logic.
3. If successful, `run.put({"type": "done", ...})` is called to log completion.
4. If an exception occurs, the error is logged via `func.error()`, and `run.put({"type": "error", ...})` followed by a "done" log is issued.
5. In the `finally` block, the working directory is restored, `run.orchestrator.close()` is called, `self.brain_hub.agent_running` is set to `False`, and the run is marked as finished (`run.finished.set()`, `run.put(None)`).

## Changing it
### Modifying the Working Directory Constraints
1. Update `AgentRunService.workspace_root()` to change the default location if `ProgramSetting.SERVER_AGENT_WORKDIR` is not set.
2. Modify `AgentRunService.refused_reason()` to adjust which system folders or paths are disallowed for a run's CWD.
3. Update `AgentRunService.resolve_cwd()` if the logic for handling relative paths needs adjustment.

### Changing Permission Timeout Behavior
1. Modify the `PERMISSION_TIMEOUT` constant at the top of the file.
2. Adjust the timeout value passed to `waiter["event"].wait(PERMISSION_TIMEOUT)` within `WebAgentIO.request_permission()`.

### Altering Default TOTP Tools
1. Change the list provided in `DEFAULT_TOTP_TOOLS`.
2. If the logic for checking TOTP tools needs to change, modify `AgentRunService.totp_tools()`.

## Contracts & pitfalls
- The `AgentRun` log (`self.events`) is strictly append-only; closing a stream does not stop the run, only a `cancel()` call does.
- Tools gated by TOTP will wait up to `PERMISSION_TIMEOUT` seconds; failure to respond results in denial.
- `AgentRunService.start()` replaces the previous run (`self.current = run`), meaning the log of the last run is kept until the next run starts.
- The execution environment (`_run`) modifies `tool_base.PROJECT_ROOT` and `os.chdir()`; this must be correctly reverted in the `finally` block to prevent side effects on other server operations.
- `AgentRunService.resolve_cwd()` enforces strict boundaries: relative paths must stay within the workspace, and absolute paths must not be system or server data folders.

## Configuration
SERVER_AGENT_WORKDIR: Controls the default folder for runs. Default is `<system>/workspace`.
SERVER_TOTP_ENABLED: Boolean flag controlling if TOTP checks are active for certain tools. Default is False.
SERVER_TOTP_TOOLS: List of tools that require TOTP approval. Default is `["execute_command", "delete_file"]`.
