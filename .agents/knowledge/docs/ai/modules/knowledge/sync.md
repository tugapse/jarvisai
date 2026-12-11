# Knowledge sync between two machines (`ai knowledge sync HOST`) (`src/ai/modules/knowledge/sync.py`)

This file manages the bidirectional synchronization of generated knowledge artifacts between a local machine and a remote knowledge server, handling state exchange, file transfer, and pruning.

## Look here to
- How to determine if a local project matches a remote project when using `ai knowledge sync`?
- What is the logic for deciding whether to pull or push a specific generated file during sync?
- How to handle the deletion of knowledge artifacts whose source files no longer exist locally?
- Where is the logic for normalizing Git remote URLs for project matching located?
- How to execute a dry run of the knowledge synchronization process?

## Not here
- The definition of project keys and identity mapping: handled by [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md).
- The process of building knowledge from source files: handled by [ai/modules/knowledge/builder.md](/ai/modules/knowledge/builder.md).
- The definition of the remote server interface: defined in [ai/services/remote_server.md](/ai/services/remote_server.md).

## How it works
### Project Identification and Matching
1. `project_identity(project)` calculates the local project's identity, including its Git remote if it exists.
2. `list_projects(service)` retrieves all projects with built knowledge from the service registry.
3. `match_project(local, remote_projects)` attempts to find the corresponding remote project based on matching Git remotes, project keys, or project names, raising `SyncError` on ambiguity.

### State Exchange and Planning
1. `sync_state(cfg)` generates the local state dictionary, including source SHA hashes and generated file metadata, using `KnowledgeBuilder`.
2. `theirs = remote.call("GET", "/api/v1/knowledge/sync/state", ...)` fetches the remote state.
3. `cfg = build_config_for(...)` constructs a `BuildConfig` using the remote state's configuration.
4. `mine = sync_state(cfg)` generates the local state based on the remote configuration.
5. `to_pull = plan(theirs, mine)` determines which files the receiver should take from the sender based on `should_take`.
6. `to_push = plan(mine, theirs)` determines which files the sender should take from the receiver.
7. `to_delete = stale(theirs, cfg)` identifies files present on the receiver but whose source is gone locally.

### Pulling Knowledge
1. If `to_pull` is non-empty, the process iterates over kinds and batches the required file relative paths (`rels`).
2. `remote.call("POST", "/api/v1/knowledge/sync/read", ...)` fetches the file content from the remote.
3. `write_files(cfg, kind, files)` writes the content to the local kind directory and updates the local state.

### Pushing Knowledge
1. If `to_push` is non-empty, the process iterates over kinds and batches the required file relative paths.
2. `read_files(cfg, kind, rels)` reads the local file content and state metadata.
3. `remote.call("POST", "/api/v1/knowledge/sync/write", ...)` sends the local files and configuration to the remote.

### Pruning and Finalization
1. `builder.prune()` identifies local files whose sources are gone, and `delete_files` removes them locally and updates the state.
2. If files were pulled or pushed, `finish(service, cfg)` registers the build configuration and exports the results to the service registry.
3. If files were pushed or deleted, `remote.call("POST", "/api/v1/knowledge/sync/finish", ...)` notifies the remote server of the local state update.

## Changing it
### Adjusting File Size Limits
1. Modify `MAX_FILE_BYTES` constant to change the maximum size allowed for a single file transfer.
2. Ensure any calling code respects this limit, as `write_files` will raise `SyncError` if exceeded.

### Changing Sync Batch Size
1. Modify the `BATCH` constant to change how many file paths are sent in a single API request for reading or deleting.
2. This affects the iteration logic within `sync_with` for both pulling and deleting.

### Modifying File Transfer Logic
1. To change the criteria for taking a file, modify the `should_take` function.
2. Update the logic within `should_take` to incorporate new checks against `incoming`, `mine`, or `source_sha`.
3. If the decision logic changes, ensure the corresponding state updates in `write_files` or `delete_files` are consistent.

## Contracts & pitfalls
- The `should_take` function dictates the core synchronization logic: if `mine` is `None`, the incoming file is taken; if hashes match, no action is taken.
- `write_files` enforces a strict size limit (`MAX_FILE_BYTES`); exceeding this results in a `SyncError`.
- `_safe_target` must be respected; any path that violates its checks (e.g., contains `..`, is absolute) will raise `SyncError`.
- `sync_with` relies on `remote.call` methods succeeding; failure in deletion (`/sync/delete`) is caught but allows the rest of the sync to proceed.
- `finish` requires the local `BuildConfig` to be correctly derived from the remote state if the local machine is adopting remote settings.

## Configuration
No configuration.
