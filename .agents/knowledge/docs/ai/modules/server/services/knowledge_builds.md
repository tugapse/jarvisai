# KnowledgeBuildService (`src/ai/modules/server/services/knowledge_builds.py`)

This file manages the lifecycle and execution of background knowledge building jobs for the server API, ensuring mutual exclusion with active agent runs.

## Look here to
- check if a knowledge build is currently running or if an agent run is active before starting a new build
- find the method to initiate a new knowledge build job for a specific project
- determine the current status of a specific knowledge build job using its ID
- see how to cancel an ongoing knowledge build job
- understand the flow when a knowledge build job completes or fails

## Not here
- the specific logic for building knowledge, which resides in the module instance ([ai/modules/server/services/knowledge_builds.py](ai/modules/server/services/knowledge_builds.md) via `self.module.get_instance().service.build)
- the definition of `AgentApiError`, which is imported from ([ai/modules/server/services/agent_runs.py](/ai/modules/server/services/agent_runs.md)).
- the definition of `func.error`, which is imported from ([ai/functions.py](/ai/functions.md)).

## How it works
### Starting a Knowledge Build Job
1. Call `KnowledgeBuildService.start(project, **params)`.
2. Acquire `self._lock`.
3. Check if `self.busy` (i.e., `self.current` is running) or if `self.agent_service.busy` is true; if so, raise `AgentApiError(409)`.
4. Acquire `self.brain_hub._lock`.
5. Check if `self.brain_hub.orchestrator.llm` is `None`; if so, raise `AgentApiError(409)`.
6. Set `self.brain_hub.agent_running = True` and `self.brain_hub.knowledge_building = True`.
7. Create a new `KnowledgeBuildJob`.
8. Set `self.current` and register the job in `self.jobs`.
9. Start a new daemon thread targeting `self._run` with the job and parameters.
10. Return the created `KnowledgeBuildJob`.

### Running the Knowledge Build Job
1. The thread executes `KnowledgeBuildService._run(job, params)`.
2. Obtain the service instance via `self.module.get_instance().service`.
3. Call `service.build(...)`, passing the job's progress and cancellation event.
4. If `service.build` completes, set `job.state` to "cancelled" if `job.report.get("cancelled")` is true, otherwise set it to "done".
5. If an exception occurs, call `func.error` and set `job.state` to "failed" with the error message.
6. In the `finally` block, set `job.finished_at`, set `self.brain_hub.agent_running = False`, and set `self.brain_hub.knowledge_building = False`.

## Changing it
### Modifying the Job State Transition Logic
1. Locate `KnowledgeBuildService._run`.
2. Adjust the conditional logic that sets `job.state` based on the return value of `service.build`.
3. Ensure that the `finally` block correctly resets the global flags (`self.brain_hub.agent_running` and `self.brain_hub.knowledge_building`) regardless of the outcome.

### Changing the Job Cancellation Mechanism
1. Modify `KnowledgeBuildJob.cancel_event` usage within `KnowledgeBuildService._run` to check for cancellation before proceeding with the build.
2. Update `KnowledgeBuildService.cancel(job_id)` to ensure it correctly calls `self.get(job_id).cancel_event.set()`.

## Contracts & pitfalls
- The system enforces mutual exclusion: `KnowledgeBuildService` cannot start if `self.busy` is true or if `self.agent_service.busy` is true.
- The `KnowledgeBuildJob` state must transition through "running" to "done", "failed", or "cancelled".
- The `finally` block in `_run` *must* execute to reset `self.brain_hub.agent_running` and `self.brain_hub.knowledge_building` to `False`.
- `KnowledgeBuildJob.progress` truncates the event list to `MAX_EVENTS` (200).

## Configuration
No configuration.
