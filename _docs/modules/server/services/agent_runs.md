## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentRuns | /modules/server/services/agent_runs.py |

This component manages the lifecycle of individual agent execution sessions driven by a web client. It handles the state tracking, event logging, and permission gating for a single, concurrent agent run, ensuring that runs operate sequentially on the server's loaded model. It provides the necessary infrastructure for streaming events and receiving asynchronous user decisions for tool execution.

Architecturally, `AgentRuns` acts as a core service layer component, sitting between the external API interface and the execution engine (`AgentOrchestrator`). It utilizes `AgentRun` to encapsulate the state of a single job, relies on `WebAgentIO` to bridge the asynchronous HTTP communication with the internal run state, and interacts with `DirectoryManager` for file system operations related to workspaces and sessions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentApiError` | Class | Custom exception raised when the server refuses an agent request, carrying an HTTP status code. |
| `WebAgentIO` | Class | Implements `AgentIO`, responsible for emitting orchestrator events to the run's log and blocking to await permission responses from the HTTP client. |
| `AgentRun` | Class | Holds the state for a single agent run, including the event log, pending permissions, and the orchestrator instance. |
| `AgentRunService` | Class | Manages the starting, tracking, and control of all agent runs, handling model loading, workspace management, and session retrieval. |
| `AgentRunService.list_pipelines()` | Method | Retrieves a list of available agent pipelines from system and user directories. |
| `AgentRunService.tasks_directory()` | Method | Returns the absolute path to the user's task template directory. |
| `AgentRunService.list_tasks()` | Method | Scans the user task folder and returns a list of available task templates. |
| `AgentRunService.read_task(name)` | Method | Reads the content of a specific task template file by name. |
| `AgentRunService.workspace_root()` | Method | Determines and ensures the existence of the default agent workspace directory. |
| `AgentRunService.list_workspace(relative)` | Method | Lists the contents (files and folders) of a specified directory within the agent workspace. |
| `AgentRunService.make_workspace_dir(relative)` | Method | Creates a new directory within the agent workspace. |
| `AgentRunService.resolve_cwd(cwd, must_exist)` | Method | Resolves a working directory path, ensuring it stays within allowed boundaries (workspace or absolute). |
| `AgentRunService.list_folder(path, hidden)` | Method | Lists the contents of any absolute directory, respecting permissions and hiding flags. |
| `AgentRunService.make_folder(path)` | Method | Creates a new directory at the specified absolute path. |
| `AgentRunService.recent_folders(limit)` | Method | Returns a list of recently used agent session directories, sorted by modification time. |
| `AgentRunService.workspace_info()` | Method | Returns metadata about the agent's workspace, including roots and recent folders. |
| `AgentRunService._session_dir(cwd)` | Method | Resolves the directory path where sessions for a given working directory should be stored. |
| `AgentRunService.list_sessions(cwd)` | Method | Retrieves a list of saved agent sessions within a specified working directory. |
| `AgentRunService.read_session(session_id, cwd)` | Method | Loads the full transcript of a saved session identified by `session_id`. |
| `AgentRunService.workdir(cwd)` | Method | Returns the resolved, canonical path for a given working directory. |
| `AgentRunService.start(...)` | Method | Initiates a new agent run, validating inputs, loading the model, and starting the background execution thread. |
| `AgentRunService.get(run_id)` | Method | Retrieves the currently active `AgentRun` instance by its ID. |
| `AgentRunService.totp_tools()` | Method | Returns the set of tools that require a TOTP code for approval, based on configuration. |
| `AgentRunService.answer_permission(...)` | Method | Resolves a pending permission request, handling TOTP verification if necessary. |
| `AgentRunService.current_info()` | Method | Returns status information about the currently active run or the last completed run. |
| `AgentRunService.cancel(run_id)` | Method | Sends a cancellation signal to a specific running agent instance. |
| `AgentRunService.cancel_current()` | Method | Sends a cancellation signal to the currently active agent instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `AgentRunService.start` method orchestrates the run setup: it validates inputs, locks the model via `brain_hub`, builds the `AgentRun` instance, and spawns a dedicated daemon thread (`_run`) to execute the `AgentOrchestrator.run_loop`. The `AgentRun` manages its state using a `threading.Condition` to safely append events (`put`) and wait for asynchronous data (`events_after`). Permission requests are managed by storing waiters in `self.pending` and blocking until the external client calls `answer_permission`.
- **Side Effects:** The code extensively interacts with the filesystem via `os` module functions (`os.makedirs`, `os.path.realpath`, `os.scandir`, etc.) for workspace and session management. It spawns background threads (`threading.Thread`) to execute the agent loop asynchronously. It also interacts with the external `brain_hub` to load and manage the LLM model state.
- **Error Handling:** `AgentApiError` is used throughout to enforce API contract violations (e.g., 404 Not Found, 400 Bad Request, 409 Conflict). The `_run` method wraps the orchestrator execution in a `try...except...finally` block to ensure the thread cleans up the environment (`os.chdir` restoration) and signals completion (`run.put(None)`), even upon failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_AGENT_WORKDIR` — Defines the default directory where agent runs are stored. If unset, a default location relative to the system directory is used.
- `SERVER_TOTP_ENABLED` — Boolean flag determining if TOTP authentication is required for sensitive tools.
- `SERVER_TOTP_TOOLS` — List of tools that require TOTP verification when `SERVER_TOTP_ENABLED` is true.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `threading`, `time`, `uuid`, `types`, `typing`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.agents.agent_io.AgentEvent](/ai/agents/agent_io.py), [ai.config.ProgramSetting](/ai/config.py), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.py), [ai.agents.tool_preview.describe_tool_request](/ai/agents/tool_preview.py), [ai.agents.session_manager.AgentSessionManager](/ai/agents/session_manager.py), [ai.tools.base](/ai/tools/base.py).