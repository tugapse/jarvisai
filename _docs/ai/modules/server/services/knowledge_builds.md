## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeBuilds | [ai/modules/server/services/knowledge_builds.py](/ai/modules/server/services/knowledge_builds.py) |

This component manages the lifecycle of background knowledge building jobs for the server API. Its primary responsibility is to orchestrate the process of building knowledge using a loaded model, ensuring that only one build runs at a time to prevent resource contention. It maintains state tracking for individual jobs, including progress events and final reports.

This service acts as a controller layer within the application architecture. It coordinates between the core system state managed by `brain_hub`, the execution context provided by `agent_service`, and the specific knowledge building logic encapsulated in the `knowledge_module`. It utilizes thread management to run builds asynchronously, interfacing with other services like [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md) for dependency checks.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeBuildJob` | Class | Represents a single knowledge build job, tracking its state, parameters, and progress events. |
| `KnowledgeBuildService` | Class | Manages the initiation, tracking, and cancellation of knowledge build jobs. |
| `KnowledgeBuildService.busy` | Property | Returns `True` if a knowledge build is currently running. |
| `KnowledgeBuildService.status` | Method | Retrieves the status of a specific project build via the knowledge module instance. |
| `KnowledgeBuildService.start` | Method | Initiates a new knowledge build job, raising an error if another build or agent run is active. |
| `KnowledgeBuildService.get` | Method | Retrieves a specific `KnowledgeBuildJob` instance using its unique ID. |
| `KnowledgeBuildService.cancel` | Method | Signals a running job to stop execution via its internal cancellation event. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `KnowledgeBuildService` uses a lock (`self._lock`) to ensure thread-safe access when checking for concurrent builds or starting a new job. When `start` is called, it checks for existing builds and agent runs, updates global flags on `brain_hub`, creates a `KnowledgeBuildJob`, and spawns a new daemon thread to execute the `_run` method. The `_run` method calls the service's `build` method, capturing progress events via the job's `progress` method.
- **Side Effects:** The code spawns new threads (`threading.Thread`) to run builds asynchronously. It modifies the state flags (`brain_hub.agent_running`, `brain_hub.knowledge_building`) on the `brain_hub` object.
- **Error Handling:** The `_run` method wraps the build execution in a `try...except` block. Any exception during the build process is caught, logged using `ai.functions.error`, and the job state is set to "failed" with the exception message recorded.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `time`, `uuid`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md)
