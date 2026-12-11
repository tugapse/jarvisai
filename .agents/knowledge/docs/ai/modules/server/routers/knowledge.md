# Knowledge Router (`src/ai/modules/server/routers/knowledge.py`)

This file exposes REST API endpoints for feeding, inspecting, and synchronizing the agents' knowledge base, handling both local file ingestion and remote synchronization.

## Look here to
- How do I start a background knowledge build for a specific project directory?
- Where can I find the current status or coverage of a project's generated knowledge?
- How do I ingest documents directly via the `/sources` POST endpoint?
- What endpoints are available for synchronizing knowledge state between machines?
- How is the agent workspace directory resolved when building knowledge?
- Which endpoints are used to search the aggregated knowledge base?

## Not here
- The specific logic for parsing source entries: found in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The implementation details of the knowledge build job lifecycle: found in [ai/modules/server/services/knowledge_builds.md](/ai/modules/server/services/knowledge_builds.md).
- The definition of project keys used for synchronization: found in [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md).
- The authentication dependency required for all routes: found in [ai/modules/server/routers/auth.md](/ai/modules/server/routers/auth.md).

## How it works
### Ingesting a new source
1. Request hits `/api/v1/knowledge/sources`.
2. If `body.documents` is present, `store.ingest_documents` is called using the provided `id` and `documents`.
3. If `body.path` is present, `parse_source_entry` is called using `_base_dir(request)` to resolve paths.
4. `store.add_source` is called with the parsed spec, potentially triggering a reload.

### Starting a knowledge build
1. Request hits `/api/v1/knowledge/build`.
2. `_project(request, body.cwd)` resolves the absolute project path.
3. `parse_kinds(body.only)` converts the requested kinds into a usable format.
4. `_builds(request).start(...)` initiates the background job using the resolved project, kinds, and other build parameters.

### Retrieving build status
1. Request hits `/api/v1/knowledge/status`.
2. `_builds(request).status(_project(request, cwd))` is called to report coverage for the specified project path.

### Synchronizing state
1. Request hits `/api/v1/knowledge/sync/state`.
2. `_sync_service(request)` initializes the module service.
3. `sync.build_config_for` is called to generate the configuration for the given project.
4. `sync.sync_state` uses this configuration to return the project's source SHAs and generated files.

## Changing it
### Modifying how source paths are resolved
1. Modify the logic within `_base_dir(request)` to change the default working directory resolution.
2. Ensure any dependent code relying on `os.getcwd()` is updated if the fallback behavior changes.

### Changing build parameters for `start_build`
1. Update the `BuildRequest` Pydantic model to accept new optional fields (e.g., `timeout`).
2. Update the call to `_builds(request).start(...)` to pass the new parameter.
3. Verify that `ai/modules/server/services/knowledge_builds.py` can handle the new parameter.

### Adjusting sync batch size
1. Modify the constant `sync.BATCH` within `ai/modules/knowledge/sync.py`.
2. Update the validation checks in `/sync/read` and `/sync/delete` to reflect the new limit.

## Contracts & pitfalls
- All routes require a valid device context, enforced by `require_device` dependency.
- `_module(request)` will raise a 503 if the knowledge module is disabled via `KNOWLEDGE_ENABLED`.
- `add_source` requires either `body.path` or `body.documents` to be present, otherwise it raises a 400.
- When ingesting documents, `body.id` must be present if `body.documents` is provided.
- Path resolution relies on `_base_dir(request)`, which defaults to `os.getcwd()` if `SERVER_AGENT_WORKDIR` is not set in the server config.
- Sync operations (`/sync/read`, `/sync/write`, `/sync/delete`) enforce a maximum batch size defined by `sync.BATCH`.

## Configuration
SERVER_AGENT_WORKDIR: Controls the base directory used for resolving relative paths when adding sources. Default is the current working directory (`os.getcwd()`).
