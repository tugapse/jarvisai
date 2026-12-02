## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeRouter | [ai/modules/server/routers/knowledge.py](/ai/modules/server/routers/knowledge.py) |

This component defines the API endpoints for managing and querying the knowledge base of the system. It provides interfaces to load, ingest, search, and retrieve specific components (like documentation or JSON metadata) from the knowledge sources. Its primary responsibility is acting as the gateway for all knowledge-related operations, ensuring they are properly authenticated and routed to the core knowledge module.

This router fits into the service layer architecture, specifically handling external HTTP requests related to knowledge management. It relies on the authentication mechanism provided by [ai/modules/server/routers/auth.py] to ensure proper device pairing. It interacts heavily with the knowledge module instance, which is initialized and managed via the application state, and utilizes services like [ai/modules/server/services/knowledge_builds.py] for asynchronous build operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| BuildRequest | Class | Data model for initiating a knowledge build job, specifying project path, mode, and file filters. |
| SourceRequest | Class | Data model for adding a new source, either by path or by ingesting documents directly. |
| list_sources | Function | Retrieves a list of currently loaded knowledge sources along with their component and document counts. |
| add_source | Function | Adds a new source to the knowledge base, either by loading a local directory or by ingesting provided documents. |
| remove_source | Function | Deletes a specific source from the knowledge base using its unique ID. |
| search | Function | Executes a hybrid search query against the entire knowledge base, returning relevant results. |
| component | Function | Retrieves a specific component (e.g., a piece of documentation or metadata) from the knowledge base using its path. |
| build_status | Function | Checks the current status of the knowledge coverage for a specified project directory. |
| start_build | Function | Initiates a new, asynchronous background build job for a project's knowledge. |
| get_build | Function | Retrieves the status and information of a specific knowledge build job ID. |
| cancel_build | Function | Attempts to cancel a running knowledge build job by its ID. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router delegates core logic to the instantiated knowledge module. For source addition, it uses `parse_source_entry` from [ai/modules/knowledge/sources.py] to validate and structure the source metadata before passing it to the module's `add_source` method. Build operations are managed by `KnowledgeBuildService`, which orchestrates interactions with the agent service.
- **Side Effects:** Interacts with the filesystem via `os.path.expanduser` and calls methods on the knowledge module which may read/write to the underlying knowledge store. It also initiates asynchronous background jobs via `KnowledgeBuildService`.
- **Error Handling:** Raises `HTTPException` for various scenarios, including module unavailability (503), invalid input (400), missing sources (404), and errors propagated from the agent service (e.g., `AgentApiError`).

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_AGENT_WORKDIR` — Defines the root working directory for the server agent processes; defaults to the current working directory if not set.

**Module Dependencies:**
- **Standard/External:** `fastapi`, `pydantic`, `os`, `typing`
- **Internal:** [ai/modules/server/routers/auth.py](/ai/modules/server/routers/auth.md), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.md), [ai/modules/server/services/knowledge_builds.py](/ai/modules/server/services/knowledge_builds.md), [ai/modules/server/services/agent_runs.py](/ai/modules/server/services/agent_runs.md)
