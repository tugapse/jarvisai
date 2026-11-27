## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **agent.py** | [/modules/server/routers/agent.py](/modules/server/routers/agent.py) |

This component defines the RESTful API endpoints for managing and executing agent pipelines, tasks, and sessions via a web client interface. Its primary responsibility is to act as the routing layer, handling incoming HTTP requests related to agent workflows, such as starting a run, listing available tools, or saving pipeline definitions.

Architecturally, this file serves as a critical controller within the server layer. It interfaces heavily with the business logic provided by [AgentRunService](/ai/modules/server/services/agent_runs.md) and [AgentRunService](/ai/modules/server/services/agent_runs.md) to execute complex operations. It relies on authentication mechanisms defined in [require_device](/ai/modules/server/routers/auth.md) to ensure authorized access to agent functionalities.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentRunRequest` | Class | Data model for initiating an agent run, including prompt, pipeline, and execution context. |
| `PermissionAnswer` | Class | Data model used to respond to permission requests during an agent run. |
| `PipelineContent` | Class | Data model used to carry the content payload when creating or updating a pipeline. |
| `PipelineCreate` | Class | Data model used to request the creation of a new pipeline. |
| `MkdirRequest` | Class | Data model specifying a path for directory creation operations. |
| `pipelines` | Function | Retrieves a list of all defined agent pipelines. |
| `tools` | Function | Retrieves a list of all available tools that pipelines can utilize. |
| `pipeline` | Function | Reads the content of a specific pipeline identified by its name. |
| `save_pipeline` | Function | Validates and overwrites an existing pipeline definition. |
| `create_pipeline` | Function | Validates and creates a new pipeline definition in the user's folder. |
| `delete_pipeline` | Function | Deletes a pipeline, preventing deletion if it is currently in use by a running agent. |
| `tasks` | Function | Retrieves a list of available task templates. |
| `task` | Function | Retrieves the content of a specific task template by name. |
| `sessions` | Function | Lists saved agent sessions, optionally filtered by a current working directory. |
| `session` | Function | Retrieves the transcript and details of a specific saved session. |
| `workspace` | Function | Returns information about the agent's workspace, including default and recent directories. |
| `fs_list` | Function | Lists the contents (files and folders) of a specified path within the filesystem. |
| `fs_mkdir` | Function | Creates a new, absolute folder, including any necessary parent directories. |
| `workspace_list` | Function | Lists files and folders within a specific path relative to the workspace root. |
| `workspace_mkdir` | Function | Creates a new folder within the agent's defined workspace. |
| `start_run` | Function | Initiates a new agent run, returning a streaming response of events. |
| `run_events` | Function | Streams events for a specific run, allowing replay from a specified sequence number. |
| `current_run` | Function | Returns the status of the currently active agent run. |
| `permission` | Function | Submits a decision (yes/no/always) to an outstanding permission request for a run. |
| `cancel` | Function | Attempts to stop a running agent process at the next safe point. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router functions primarily act as request handlers, delegating complex state management, execution, and data retrieval to the injected `AgentRunService` instance. For streaming endpoints (`start_run`, `run_events`), the logic involves setting up an asynchronous generator (`_stream`) to yield Server-Sent Events (SSE) while monitoring the run's state. Permission handling involves calling the service and then logging the decision via `_audit`.
- **Side Effects:** The code interacts heavily with the filesystem (via `_service(request).list_folder`, `_service(request).make_folder`, etc.), communicates over the network (via HTTP requests), and mutates the state of running agent processes (starting, canceling, answering permissions).
- **Error Handling:** It uses `HTTPException` extensively to translate internal service errors (`AgentApiError`, `PipelineError`) into appropriate HTTP status codes for the client. The `_call` wrapper centralizes the translation of `AgentApiError` into HTTP responses.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `asyncio`, `json`, `typing`, `fastapi`, `pydantic`
- **Internal:** [require_device](/ai/modules/server/routers/auth.md), [AgentRunService](/ai/modules/server/services/agent_runs.md), [AgentApiError](/ai/modules/server/services/agent_runs.md), [pipelines](/ai/modules/server/services/pipelines.md), [PipelineError](/ai/modules/server/services/pipelines.md), [get_hil_tools](/ai/agents/agent_orchestrator.md)