## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentRunService | /src/ai/modules/server/services/agent_runs.py |

This component manages the lifecycle of individual agent execution sessions driven by a web client interface. Its primary responsibility is to encapsulate the state of a single agent run, handling event logging, managing asynchronous tool permission requests, and coordinating the execution loop using a background thread. It ensures that runs operate within defined boundaries, such as the server's designated workspace.

This service acts as the central controller for running agents on the server. It integrates the agent orchestration logic with the server's state management, utilizing [ai/modules/server/brain_hub.md] to access the loaded model and [ai/services/directory_manager.py] for file system operations. It provides APIs for listing available pipelines and sessions, fitting into the application's service layer for remote interaction.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentApiError` | Class | Custom exception raised when the server refuses an agent request, containing an HTTP status code and detail message. |
| `WebAgentIO` | Class | Implements [ai/agents/agent_io.md] interface, responsible for emitting orchestrator events to a run's log and blocking to await HTTP permission answers. |
| `AgentRun` | Class | Holds the complete state for a single agent execution, including the event log, pending permissions, and the orchestrator instance. |
| `AgentRunService` | Class | Manages starting, tracking, and controlling all active and historical agent runs. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `AgentRunService.start` validates inputs, acquires locks on the brain hub to ensure model consistency, and spawns a dedicated thread (`_run`) to execute the `AgentOrchestrator.run_loop`. `AgentRun` manages its state via a `threading.Condition` for thread-safe event logging (`put`) and retrieval (`events_after`). `WebAgentIO.request_permission` uses a `threading.Event` to block the agent thread until a decision is received from the external HTTP client.
- **Side Effects:** The code interacts heavily with the filesystem via `DirectoryManager` for listing pipelines and managing workspaces. It spawns background threads for each active run. It reads/writes to the filesystem when listing pipelines or managing workspaces.
- **Error Handling:** `AgentApiError` is used extensively to signal controlled failures (e.g., 404 Not Found, 409 Conflict). `AgentRun._run` catches general exceptions during execution, logs them via `func.error`, and ensures the run is marked as finished.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_AGENT_WORKDIR` — Specifies the default working directory for agent runs. If unset, a system default is used.
- `SERVER_TOTP_ENABLED` — Boolean flag determining if TOTP authentication is required for sensitive tools.
- `SERVER_TOTP_TOOLS` — List of tools that require TOTP approval when `SERVER_TOTP_ENABLED` is true.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `threading`, `time`, `uuid`, `typing`
- **Internal:** [ai/functions.md], [ai/agents/agent_io.md], [ai/config.md], [ai/services/directory_manager.py], [ai/agents/tool_preview.py], [ai/modules/server/brain_hub.md], [ai/modules/server/exceptions.md], [ai/tools/base.md], [ai/agents/session_manager.md]
