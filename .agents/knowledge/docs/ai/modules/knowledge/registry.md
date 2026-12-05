# KnowledgeRegistry (`src/ai/modules/knowledge/registry.py`)

This file manages a thread-safe, JSON-file backed registry that maps project identifiers to their configured knowledge sources and build metadata.

## Look here to
- How to find the default location for the `projects.json` registry file?
- How to register new knowledge sources for a specific project?
- How to retrieve the list of all configured knowledge sources for a project?
- How to remove a specific knowledge source from a project's configuration?
- What is the process for updating a project's build configuration?

## Not here
- The definition of a knowledge source object itself: see [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The root directory determination logic: see [ai/functions.md](/ai/functions.md).
- The overall structure of the knowledge system: see [ai/modules/knowledge/__init__.md](/ai/modules/knowledge/__init__.md).

## How it works
### Loading the Registry
1. `KnowledgeRegistry.__init__` initializes the registry, defaulting to `default_registry_path()` if no path is provided.
2. `_load` attempts to read and parse `self.path` as JSON; returns `{}` on `FileNotFoundError` or other exceptions.
3. `projects` acquires `_LOCK` and calls `_load` to return the entire registry dictionary.

### Updating a Project Entry
1. `_update` acquires `_LOCK`.
2. It calls `_load` to get the current data.
3. It retrieves or initializes the entry for the given `project` key.
4. It executes the provided function `fn` (e.g., `apply` in `add_sources`) on the entry.
5. It sets `entry["updated_at"]` to the current time.
6. It saves the modified data using `_save`.

### Saving the Registry
1. `_save` ensures the directory for `self.path` exists via `os.makedirs`.
2. It writes the data to a temporary file (`tmp`) using the process ID.
3. It atomically replaces the original file with the temporary file using `os.replace`.

## Changing it
### Modifying the Default Registry Path
1. Change the logic inside `default_registry_path()` to use a different base directory or fallback mechanism.
2. Ensure that any calling code relying on the default path is updated if the fallback behavior changes.

### Changing Source Registration Logic
1. Modify the `apply` function within `add_sources` to alter how sources are merged (e.g., changing the logic for replacing sources with the same ID).
2. Ensure that `SourceSpec` objects passed in adhere to the expected structure for the `apply` function.

## Contracts & pitfalls
- All writes to the registry are protected by `_LOCK` to ensure thread safety.
- Writes are atomic via temporary file replacement (`os.replace`).
- `_load` returns `{}` if the file is missing or corrupted, which is the expected behavior for initialization.
- `add_sources` filters out sources starting with "memory://" before registration.
- `project_key` normalizes paths using `os.path.normpath` and `os.path.abspath`.

## Configuration
No configuration.
