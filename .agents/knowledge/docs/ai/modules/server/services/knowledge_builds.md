# KnowledgeBuildService (`src/ai/modules/server/services/knowledge_builds.py`)

This file manages the lifecycle of asynchronous knowledge building jobs initiated via the server API, ensuring mutual exclusion with active agent runs.

## Look here to
- How to start a new knowledge build job for a specific project?
- Where is the current status of the knowledge build service exposed?
- How to check if a knowledge build is currently running?
- What are the constraints preventing concurrent knowledge builds or agent runs?
- How to retrieve the detailed status of a specific job using its ID?
- How to cancel a running knowledge build job?

## Not here
- The definition of the `KnowledgeBuildJob` state transitions: handled within this file.
- The core logic for building knowledge: delegated to the knowledge module instance (`self.module.get_instance().service.build`).
- The definition of `AgentApiError`: imported from [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md).
- The definition of the LLM object: accessed via `self.brain_hub.orchestrator.llm`.

## How it works
### Starting a Knowledge Build
1. Call `KnowledgeBuildService.start(project, **params)`.
2. The service acquires `self._lock` and checks if `self.busy` or if `self.agent_service.busy` is true; raises `AgentApiError(409)` if either is true.
3. The service acquires `self.brain_hub._lock` and sets `self.brain_hub.agent_running = True` and `self.brain_hub.knowledge_building = True` if the LLM is loaded.
4. A `KnowledgeBuildJob` is instantiated and set as `self.current`.
5. A new daemonized `threading.Thread` is started, targeting `_run` with the job and parameters.
6. The newly created `KnowledgeBuildJob` object is returned immediately.

### Running the Build Job
1. The `_run` method executes in a separate thread.
2. It retrieves the service instance from `self.module.get_instance().service`.
3. It calls `service.build(job.project, llm=self.brain_hub.orchestrator.llm, on_progress=job.progress, cancel_event=job.cancel_event, **params)` to execute the build.
4. If `service.build` completes, the job state is set to "cancelled" if the report indicates cancellation, otherwise "done".
5. If any exception occurs, `func.error` is called, and the job state is set to "failed" with the error message.
6. In the `finally` block, `job.finished_at` is set, and `self.brain_hub.agent_running` and `self.brain_hub.knowledge_building` are reset to `False`.

## Changing it
### Modifying the concurrency checks
1. Modify the logic within `KnowledgeBuildService.start` to change the conditions checked against `self.busy` or `self.agent_service.busy`.
2. Ensure that any changes to the blocking conditions are reflected in the documentation for `KnowledgeBuildService.start`.

### Changing the job reporting mechanism
1. Modify the `KnowledgeBuildJob.progress` method to alter how events are stored (e.g., change `MAX_EVENTS` or the trimming logic).
2. If the event structure changes, update the expected structure in the documentation for the knowledge module service call.

## Contracts & pitfalls
- The system enforces strict mutual exclusion: a knowledge build cannot start if an agent run is active, and vice versa.
- The `_run` method relies on `self.brain_hub.orchestrator.llm` being non-None before setting `self.brain_hub.knowledge_building = True`.
- The `KnowledgeBuildJob.progress` method truncates the event list to `MAX_EVENTS` (200).
- The `KnowledgeBuildService.start` method requires `self.brain_hub` to have a `_lock` attribute for thread safety during state changes.

## Configuration
No configuration.
