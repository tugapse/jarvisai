# Knowledge Router (`src/ai/modules/server/routers/knowledge.py`)

This file exposes REST API endpoints for feeding, inspecting, searching, and building the agents' knowledge base, managing both component JSON and Markdown documentation.

## Look here to
- How do I start a background knowledge build for a specific project directory?
- Where can I find the status or results of a running knowledge build job?
- How do I ingest documents directly via the API rather than scanning a local path?
- Which endpoint lists all currently loaded sources in the knowledge base?
- How do I perform a hybrid search across the knowledge base using a query string?
- What are the required parameters for `BuildRequest` when initiating a build?

## Not here
- The definition of required authentication/device pairing: handled by [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).
- The logic for parsing source entries from disk: defined in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The implementation details of the build job lifecycle: managed by [ai/modules/server/services/knowledge_builds.md](/ai/modules/server/services/knowledge_builds.md).
- The specific error handling for agent API interactions: detailed in [ai/modules/server/services/agent_runs.md](/ai/modules/server/services/agent_runs.md).

## How it works
### Listing Sources
1. Request hits `list_sources` endpoint.
2. `_module(request)` retrieves the knowledge module instance.
3. `module.get_instance().list_sources()` is called to return loaded sources.

### Adding Documents (Ingestion)
1. Request hits `add_source` endpoint with `SourceRequest` body.
2. If `body.documents` is present, `module.get_instance().ingest_documents()` is called, requiring a non-null `body.id`.
3. If `body.documents` is absent, the code checks for `body.path`.
4. If `body.path` is present, `parse_source_entry` is called to create a specification (`spec`).
5. `store.add_source(spec, reload=True)` is called, which may raise `FileNotFoundError`.

### Searching Knowledge
1. Request hits `search` endpoint with query `q`.
2. `_module(request).get_instance().search()` is called, using `top_k` (capped between 1 and 25) and optional `source` list.

### Starting a Build
1. Request hits `start_build` endpoint with `BuildRequest` body.
2. `_project(request, body.cwd)` resolves the absolute project path.
3. `parse_kinds(body.only)` converts the `only` filter into a list of kinds.
4. `_builds(request).start(...)` initiates the background job, passing resolved parameters.

### Getting Build Status
1. Request hits `build_status` endpoint with optional `cwd`.
2. `_project(request, cwd)` resolves the project path.
3. `_builds(request).status(project)` returns the coverage status for that project.

## Changing it
### Modifying Source Ingestion Logic
1. Modify the logic within `add_source` to handle new ingestion methods (e.g., streaming).
2. Ensure validation checks for `body.id` and `body.path` remain robust.
3. If changing how `parse_source_entry` is called, ensure the necessary imports from [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md) are updated or the call signature is adjusted.

### Changing Build Parameters
1. Adjust the default values or constraints within the `BuildRequest` Pydantic model.
2. If changing how `kinds` are parsed, update the logic in `parse_kinds` (located in [ai/modules/knowledge/builder.md](/ai/modules/knowledge/builder.md)).
3. Update the call to `_builds(request).start(...)` to pass new parameters to the build service.

## Contracts & pitfalls
- The knowledge module must be enabled, otherwise `_module(request)` raises a 503 error if `KNOWLEDGE_ENABLED` is false in the application state.
- `add_source` requires either `body.path` or `body.documents` to be present; otherwise, it raises a 400 error.
- When ingesting documents, `body.id` must be provided if `body.documents` is not null.
- The `top_k` parameter in `/search` is internally clamped between 1 and 25.
- The `_project` function relies on `agent_service` being available in `request.app.state` to resolve CWD correctly; otherwise, it defaults to `os.getcwd()`.

## Configuration
No configuration.
