## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **KnowledgeBuilds** | [modules/server/services/knowledge_builds.py](/modules/server/services/knowledge_builds.py) |

This component manages the lifecycle of background knowledge building jobs for the server API. Its primary responsibility is to coordinate the execution of knowledge builds, ensuring that only one build runs at a time and coordinating with the agent execution service to prevent resource contention. It provides mechanisms to start, track, and cancel these long-running background tasks.

This service acts as a core service layer component within the application architecture. It utilizes state management (`KnowledgeBuildJob`) to track progress and interacts heavily with external services, specifically `brain_hub` and `agent_service`, to manage global state flags like `agent_running` and `knowledge_building`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeBuildJob` | Class | Represents a single, trackable knowledge build job, holding state, parameters, and event history. |
| `KnowledgeBuildService` | Class | Manages the queue and execution of knowledge build jobs. |
| `KnowledgeBuildService.busy` | Property | Returns `True` if a knowledge build is currently running. |
| `KnowledgeBuildService.status` | Method | Retrieves the current status of a knowledge build for a specific project via the knowledge module. |
| `KnowledgeBuildService.start` | Method | Initiates a new knowledge build job, checking for existing runs and model availability before spawning a background thread. |
| `KnowledgeBuildService.get` | Method | Retrieves a specific `KnowledgeBuildJob` instance using its unique ID. |
| `KnowledgeBuildService.cancel` | Method | Signals a running job to cancel by setting its internal threading event. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `KnowledgeBuildService` uses a `threading.Lock` to ensure thread-safe access to the `current` job and the `jobs` dictionary. When `start` is called, it checks for mutual exclusion constraints (no active build, no active agent run, model loaded). The actual execution happens in a dedicated daemon thread (`_run`), which calls the underlying service's `build` method. State transitions (`running` -> `done`/`failed`/`cancelled`) are managed within this thread.
- **Side Effects:** The code spawns new threads (`threading.Thread`) for asynchronous job execution. It mutates the global state flags (`self.brain_hub.agent_running`, `self.brain_hub.knowledge_building`) on the `brain_hub` object. It calls external service methods (`service.build`).
- **Error Handling:** The `_run` method wraps the build execution in a `try...except` block. Any exception during the build process is caught, logged via `func.error`, and results in the job state being set to `"failed"`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `time`, `uuid`, `typing`
- **Internal:** [ai.functions](/ai/functions.py)
- **Internal:** `ai.modules.server.services.agent_runs` (Used for `AgentApiError`)