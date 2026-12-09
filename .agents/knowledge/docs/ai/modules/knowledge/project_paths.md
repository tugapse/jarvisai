# Project Paths Mapping (`src/ai/modules/knowledge/project_paths.py`)

This file maps abstract knowledge paths (like 'ai/agents/context_sentinel.py') to their absolute, project-rooted file system paths (like '@ROOT/ai/agents/context_sentinel.py').

## Look here to
- How do I convert a knowledge path string into its full project path?
- Where is the logic to search for a file both directly under a root and within preferred subdirectories?
- How can I ensure thread-safe access when caching path resolutions?
- What is the default root used if no root is provided to `project_path`?

## Not here
- The definition of the project root itself: handled by `ai.tools.base.get_project_root` ([ai/tools/base.md](/ai/tools/base.md)).
- The specific knowledge paths used by agents: these are passed into this module.

## How it works
### Resolving a Project Path
1. `project_path(path, root)` is called with a knowledge path.
2. If the path starts with "@ROOT", it is returned immediately.
3. The function determines the absolute `root` directory, defaulting to the result of `_project_root()` (which calls `ai.tools.base.get_project_root()`).
4. It checks the cache `_found` using the key `(root, p)`. If present, the cached path is returned.
5. It attempts to find the file directly at `os.path.join(root, p)`. If found, it returns the "@ROOT/" prefixed path.
6. If not found directly, it iterates through directories returned by `_candidate_dirs(root)`.
7. For each candidate directory `d`, it checks if `os.path.isfile(os.path.join(root, d, p))` is true. If found, it returns the "@ROOT/{d}/{p}" path and breaks the loop.
8. If a path is found in step 5 or 7, it is stored in the `_found` cache before being returned.
9. If no path is found, `None` is returned.

### Displaying a Path
1. `display_path(path, root)` calls `project_path(path, root)`.
2. If `project_path` returns a path, that path is returned; otherwise, the original `path` is returned.
3. A generic `try...except` block ensures the original path is returned if any exception occurs during resolution.

## Changing it
### Modifying Directory Search Order
1. Change the `_PREFERRED` tuple in `src/ai/modules/knowledge/project_paths.py` to alter the order in which subdirectories are searched for files.
2. Update the sorting logic within `_candidate_dirs` if the preference logic needs refinement beyond simple tuple ordering.

### Changing Excluded Directories
1. Modify the `_SKIP` set in `src/ai/modules/knowledge/project_paths.py` to include or exclude specific directories from the recursive search.

## Contracts & pitfalls
- The function relies on `ai.tools.base.get_project_root` providing a consistent and correct project root.
- The search order prioritizes direct files, then directories listed in `_PREFERRED` (e.g., "src" before "lib").
- The cache (`_found`) is thread-safe due to `threading.Lock()`, but stale data could persist if the underlying filesystem changes outside of the application's knowledge scope.
- `display_path` will always return a string, even if resolution fails, by falling back to the input `path`.

## Configuration
No configuration.
