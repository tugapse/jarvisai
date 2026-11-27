## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **knowledge.py** | [modules/server/routers/knowledge.py](/modules/server/routers/knowledge.py) |

This component defines the API endpoints for managing and querying the agents' collective knowledge base, which encompasses both structured component JSON data and unstructured Markdown documentation. It acts as the primary interface for external systems to interact with the knowledge repository, allowing for the ingestion of new data sources or the retrieval of existing knowledge.

Architecturally, this file functions as a RESTful router within the server layer. It relies on the `require_device` dependency from [ai/modules/server/routers/auth.py](/ai/modules/server/routers/auth.py) to ensure proper device context. It delegates core knowledge operations—like listing sources, ingesting documents, and searching—to the `knowledge` module instance, which is retrieved via the `_module` helper function.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `BuildRequest` | Class | Defines the payload structure for starting a knowledge build job, including parameters like `cwd`, `mode`, and `files`. |
| `SourceRequest` | Class | Defines the payload structure for adding a data source, supporting either path-based loading or direct document ingestion. |
| `list_sources` | Function | GET `/sources`. Returns a dictionary containing the counts of loaded sources and their associated components/documents. |
| `add_source` | Function | POST `/sources`. Adds a new source either by loading a local path or by ingesting documents provided in the request body. |
| `remove_source` | Function | DELETE `/sources/{source_id}`. Removes a specified source ID from the knowledge base. |
| `search` | Function | GET `/search`. Executes a hybrid search query across the knowledge base, returning relevant results based on the query string `q`. |
| `component` | Function | GET `/component`. Retrieves a specific knowledge component identified by its path. |
| `build_status` | Function | GET `/status`. Checks the coverage status of the knowledge generated for a specified project directory. |
| `start_build` | Function | POST `/build`. Initiates a background knowledge build job for a project, returning a job identifier. |
| `get_build` | Function | GET `/build/{job_id}`. Retrieves the current status and information for a specific knowledge build job. |
| `cancel_build` | Function | POST `/build/{job_id}/cancel`. Attempts to cancel a running knowledge build job. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router uses dependency injection via `Depends(require_device)` to access the necessary operational context. Helper functions like `_module` and `_base_dir` manage access to the application state (`request.app.state`) to retrieve the knowledge module instance and the base working directory. Build operations are managed by the `KnowledgeBuildService`, which is instantiated lazily upon the first request.
- **Side Effects:** The code interacts heavily with the filesystem via `os.path.expanduser` and relies on the underlying `store.add_source` method (which handles file loading). It also interacts with the application state (`request.app.state`) to manage build jobs and module instances.
- **Error Handling:** It raises `HTTPException` for various failure modes, including module unavailability (503), invalid input (400), source not found (404), and agent API errors (propagated from `AgentApiError`).

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_AGENT_WORKDIR` — Specifies the root working directory for the server agent, used as the base path for relative file operations.

**Module Dependencies:**
- **Standard/External:** `os`, `typing`, `fastapi`, `pydantic`.
- **Internal:** [ai/modules/server/routers/auth.py](/ai/modules/server/routers/auth.py), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.py), [ai/modules/server/services/knowledge_builds.py](/ai/modules/server/services/knowledge_builds.py), [ai/modules/server/services/agent_runs.py](/ai/modules/server/services/agent_runs.py).