# KnowledgeModule (`src/ai/modules/knowledge/knowledge_module.py`)

This file wraps the `KnowledgeStore`, managing the loading, registration, and lifecycle of knowledge sources based on configuration, project context, and runtime needs.

## Look here to
- How do I initialize the knowledge service with specific database paths or vector settings?
- Where do I register sources for a specific project folder to ensure they load later?
- How can I force the loading of sources registered for a given project key?
- What happens if a source path specified in configuration cannot be found during loading?
- How is the knowledge service initialized and linked to the store?

## Not here
- The definition of a source specification: handled by [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The core storage mechanism and querying: handled by [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md).
- The logic for building the service from the store and registry: handled by [ai/modules/knowledge/builder.md](/ai/modules/knowledge/builder.md).

## How it works
### Initializing the Knowledge Service
1. Call `initialize()`: If not initialized, it acquires a lock, creates a `KnowledgeStore` instance using `db_path` and `use_vectors`, instantiates `KnowledgeService` using the store and registry, and sets the service on the store.
2. If `config_sources` are provided during initialization, `add_sources` is called immediately.

### Loading Sources from Configuration/Runtime
1. Call `add_sources(entries, base_dir, project, remember)`: It retrieves the `KnowledgeStore` instance.
2. It iterates over entries, resolving them into `SourceSpec` objects using `resolve_sources`.
3. For each spec, it checks if the store already has the path; if not, it attempts to add the source to the store.
4. File errors (`FileNotFoundError`) or general exceptions during loading are logged via `func.error` but do not halt the process.
5. If `remember` is true and a `project` or `base_dir` is provided, the loaded specs are added to the `KnowledgeRegistry`.

### Ensuring Project Sources are Loaded
1. Call `ensure_project(project)`: It retrieves the project-specific source specs from the `KnowledgeRegistry` using `project_key`.
2. It filters these specs to find those not already present in the `KnowledgeStore`.
3. It attempts to add these missing specs to the store, logging warnings or errors as appropriate.
4. The project key is added to `self._projects_loaded` to prevent re-loading in the current process.

## Changing it
### Modifying Source Loading Behavior
1. Adjust the logic within `add_sources` to change how `FileNotFoundError` is handled (e.g., changing `func.error` to `func.log`).
2. If changing error handling, ensure any downstream components relying on the error logging contract are updated.

### Changing Project Source Persistence
1. Modify the `remember` logic inside `add_sources` to alter when sources are registered in the `KnowledgeRegistry`.
2. If changing persistence, ensure that the `KnowledgeRegistry` ([ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md)) correctly handles the new registration state.

## Contracts & pitfalls
- The `KnowledgeModule` relies on `self._lock` to ensure thread-safe initialization (`initialize`).
- `add_sources` logs errors but continues processing other sources; this non-blocking failure mode must be expected.
- `ensure_project` only loads sources once per process for a given project key, tracked by `self._projects_loaded`.
- The `KnowledgeStore` must correctly implement `has_source_path` for the skipping logic in `add_sources` to function correctly.

## Configuration
No configuration.
