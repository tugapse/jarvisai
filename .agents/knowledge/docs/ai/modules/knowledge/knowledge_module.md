# KnowledgeModule (`src/ai/modules/knowledge/knowledge_module.py`)

This file wraps the `KnowledgeStore`, managing the loading, registration, and isolation of knowledge sources based on configuration, runtime feeds, and project context.

## Look here to
- How to load sources specified in configuration or runtime feeds using `add_sources`.
- How to ensure a specific project's registered sources are loaded into the store using `ensure_project`.
- Where to find the list of sources belonging to other projects when running in a specific project context (`foreign_sources`).
- How to initialize the knowledge service and store using `initialize`.

## Not here
- The definition of a source specification: found in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The core logic for managing source paths and metadata: found in [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md).
- The mechanism for tracking project-specific source registrations: found in [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md).

## How it works
### Initialization Flow
1. Call `initialize()`: Checks `_is_initialized` under `_lock`.
2. If not initialized, it creates a `KnowledgeStore` instance using `db_path` and `use_vectors`.
3. It creates a `KnowledgeService` instance, linking the store and registry.
4. It sets the store's `service` attribute to the newly created service.
5. Sets `_is_initialized` to `True`.
6. If `config_sources` are present, it calls `add_sources` with `remember=False`.

### Loading Sources from Entries Flow
1. Call `add_sources(entries, base_dir, project, remember)`: Retrieves the `KnowledgeStore` instance via `get_instance()`.
2. Iterates over specs resolved by `resolve_sources`.
3. For each spec, it checks if the store already has the path via `store.has_source_path(spec.path)`. If so, it continues.
4. Attempts to add the source using `store.add_source(spec)`, catching `FileNotFoundError` or general exceptions and logging them via `func.error`.
5. If `remember` is true and `owner` is set, it attempts to register the loaded specs in the `registry` via `self.registry.add_sources(owner, loaded)`, logging errors if registration fails.

### Ensuring Project Sources Flow
1. Call `ensure_project(project)`: Retrieves the `KnowledgeStore` instance.
2. Generates a unique `key` using `project_key(project)`.
3. Fetches all registered specs for that key from `self.registry.sources(key)`.
4. Filters these specs to find `missing` ones not present in the store.
5. Iterates over `missing` specs, attempting to add them to the store via `store.add_source(spec)`, logging warnings or errors upon failure.
6. If sources were loaded and the key is new to `_projects_loaded`, it logs the load event and adds the key to `_projects_loaded`.

## Changing it
### Changing how sources are loaded from configuration
1. Modify the `config_sources` iterable passed to `KnowledgeModule.__init__`.
2. If you need to change how sources are resolved, modify the logic within `resolve_sources` in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
3. If you need to change how sources are registered for future use, modify the `remember` flag logic in `add_sources`.

### Modifying project source isolation
1. To change how project keys are generated, modify `project_key` in [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md).
2. To alter the logic for determining "other" projects, modify the iteration and comparison logic within `foreign_sources`.

## Contracts & pitfalls
- The `KnowledgeStore` maintains a single instance across the process; concurrent access to the store's state must be managed externally or via the module's internal lock during initialization.
- `add_sources` logs errors for missing files but continues processing other sources; it does not raise exceptions for individual source loading failures.
- `ensure_project` only loads sources if they are missing from the store; it does not re-add already loaded sources.
- `foreign_sources` relies on `project_key` correctly mapping project names to unique identifiers used by the registry.

## Configuration
No configuration.
