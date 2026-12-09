# KnowledgeRegistry (`src/ai/modules/knowledge/registry.py`)

This file manages a thread-safe, JSON-file backed registry that maps project paths to their configured knowledge sources and build settings.

## Look here to
- find the default path for the `projects.json` registry file
- understand how to register or update knowledge sources for a specific project
- check the current configuration (build settings) for a project
- determine if a specific knowledge source ID exists for a project
- see how the registry handles file loading errors
- implement atomic updates to the registry data

## Not here
- The definition of a `SourceSpec`: provided by [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The root directory determination logic: relies on [ai/functions.md](/ai/functions.md).
- The structure of the data stored in the registry: defined by the JSON structure in `projects.json`.

## How it works
### Loading the Registry
1. `KnowledgeRegistry.__init__` initializes the registry, defaulting to `default_registry_path()` if no path is provided.
2. `_load()` attempts to read `self.path` as JSON; returns `{}` on `FileNotFoundError` or any other exception, logging an error via `func.error`.
3. `projects()` acquires `_LOCK` and calls `_load()` to return the entire registry dictionary.

### Updating a Project Entry
1. `_update(project, fn)` acquires `_LOCK`.
2. It calls `_load()` to get the current data.
3. It retrieves the existing entry for the project key, defaulting to `{"sources": [], "build": {}}`.
4. It executes the provided function `fn` against the entry.
5. It sets `entry["updated_at"] = time.time()`.
6. It saves the modified data using `_save(data)`.
7. `_save(data)` creates the directory structure, writes data to a temporary file (`.pid.tmp`), and atomically replaces the target file using `os.replace`.

### Adding Sources
1. `add_sources(project, specs)` filters out invalid or memory-based specs.
2. It calls `_update(project, apply)`, where `apply` iterates through new specs, removing any existing sources matching the same path or ID, and appends the new specs.

### Removing a Source
1. `remove_source(project, source_id)` calls `_update(project, apply)`, where `apply` filters the sources list to exclude any source matching `source_id`.
2. It returns `True` if the count of removed sources is greater than zero.

## Changing it
### Changing the default registry location
1. Modify `default_registry_path()` to use a different base directory or fallback logic.
2. Ensure any calling code that relies on the default path is updated if the fallback logic changes.

### Modifying source addition logic
1. Change the filtering logic inside `add_sources` (e.g., changing the exclusion criteria for `memory://` paths).
2. If the logic for merging sources needs to change (e.g., how duplicates are handled), modify the `apply` function passed to `_update`.

## Contracts & pitfalls
- All writes are atomic via temporary file replacement (`os.replace`).
- The registry is thread-safe due to `_LOCK` (a `threading.RLock`).
- `project_key(project)` normalizes paths using `os.path.normpath` and `os.path.abspath`, ensuring consistent keys across different inputs.
- `_load()` returns `{}` on any I/O or JSON parsing error, meaning the registry starts empty if the file is corrupted or missing.
- `add_sources` explicitly ignores sources whose path starts with `"memory://"`.

## Configuration
No configuration.
