## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentRouter | /ai/modules/server/routers/agent.py |

This component defines the API endpoints for managing and interacting with agent pipelines and runs via a web client interface. Its primary responsibility is to expose RESTful and Server-Sent Event (SSE) interfaces that allow users to initiate, monitor, and control complex agent workflows, including tasks, tools, and session management.

This router serves as the primary controller layer for agent execution within the application architecture. It relies heavily on the `AgentRunService` found in [ai/modules/server/services/agent_runs.md] to handle the business logic of running agents, and it integrates with authentication mechanisms defined in [ai/modules/server/routers/auth.md] to ensure proper device authorization for all requests.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentRunRequest` | Class | Data model for initiating an agent run, containing prompt, pipeline, task, and configuration options. |
| `PermissionAnswer` | Class | Data model used to respond to permission requests during an active run, including the decision and optional TOTP code. |
| `pipelines` | Function | GET endpoint to list all available pipelines. |
| `tools` | Function | GET endpoint to list all available tools that agents can utilize. |
| `pipeline` | Function | GET endpoint to retrieve the content of a specific pipeline by name. |
| `save_pipeline` | Function | PUT endpoint to validate and overwrite an existing pipeline definition. |
| `create_pipeline` | Function | POST endpoint to validate and create a new pipeline definition. |
| `delete_pipeline` | Function | DELETE endpoint to remove a specified pipeline. |
| `tasks` | Function | GET endpoint to list available task templates. |
| `task` | Function | GET endpoint to retrieve the content of a specific task template by name. |
| `sessions` | Function | GET endpoint to list saved conversation sessions, optionally filtered by a current working directory. |
| `session` | Function | GET endpoint to retrieve the transcript of a specific saved session. |
| `workspace` | Function | GET endpoint providing metadata about the agent's working environment, including default and recent directories. |
| `fs_list` | Function | GET endpoint to list contents (files/folders) within a specified filesystem path. |
| `fs_mkdir` | Function | POST endpoint to create a new, absolute directory structure. |
| `workspace_list` | Function | GET endpoint to list folders and files within the agent's workspace, relative to the root. |
| `workspace_mkdir` | Function | POST endpoint to create a new directory structure within the agent's workspace. |
| `start_run` | Function | POST endpoint that initiates a new agent run and returns a streaming response of events. |
| `run_events` | Function | GET endpoint to stream events for a specific run, allowing for replay from a specified sequence number. |
| `current_run` | Function | GET endpoint to retrieve the status of the currently active agent run. |
| `permission` | Function | POST endpoint used to submit a decision (yes/no/always) for a pending permission request during a run. |
| `cancel` | Function | POST endpoint used to request the termination of a running agent session. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router acts as a dispatcher, routing HTTP requests to specific methods within the `AgentRunService`. For run initiation (`start_run`), it delegates the complex execution to `service.start` and returns a `StreamingResponse` wrapping the event stream generator. File system operations (`fs_mkdir`, `workspace_mkdir`) involve calling service methods that handle path creation and auditing.
- **Side Effects:** The component has significant side effects, including: interacting with the network (via HTTP requests), reading/writing to the filesystem (via service calls for pipelines, tasks, and workspace management), and mutating external state (via `_audit` calls which update the application's audit log).
- **Error Handling:** It extensively uses `HTTPException` to translate internal service errors (`AgentApiError`, `PipelineError`) into appropriate HTTP status codes for the client. The `_call` helper function centralizes this translation.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `json`, `typing`, `fastapi`, `pydantic`.
- **Internal:** [ai/modules/server/routers/auth.md], [ai/modules/server/services/agent_runs.md], [ai/modules/server/services/pipelines.md], [ai/agents/agent_orchestrator.md].
