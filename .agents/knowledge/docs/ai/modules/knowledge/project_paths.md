# Project Paths Mapping (`src/ai/modules/knowledge/project_paths.py`)

This file translates knowledge paths (which are relative to a generation root) into absolute project paths prefixed with `@ROOT/`, facilitating filesystem operations within the project context.

## Look here to
- How to resolve a knowledge path string into its absolute `@ROOT/...` project path?
- What directories are prioritized when searching for a file referenced by a knowledge path?
- How to ensure thread-safe caching of resolved project paths?
- How to get the absolute root directory of the current project?

## Not here
- The definition of the project root: handled by `ai.tools.base.get_project_root` ([ai/tools/base.md](/ai/tools/base.md)).
- The specific knowledge paths used by agents: these are passed into this module.

## How it works
### Resolving a project path
1. `project_path(path, root)` is called with a knowledge path string.
2. If the path starts with `@ROOT`, it is returned immediately.
3. The function determines the absolute `root` directory, defaulting to the project root obtained via `_project_root()`, which calls `get_project_root()` from [ai/tools/base.md](/ai/tools/base.md).
4. It checks the cache `_found` using the key `(root, p)`. If present, the cached path is returned.
5. It checks for the file directly in `<root>/<path>`. If found, it returns `@ROOT/<path>`.
6. If not found, it iterates through candidate subdirectories returned by `_candidate_dirs(root)`.
7. For each subdirectory `d`, it checks if the file exists at `<root>/<d>/<path>`. If found, it returns `@ROOT/<d>/<path>` and breaks the search.
8. If a path is found, it is stored in `_found` before being returned.
9. If no path is found, `None` is returned.

### Displaying the path
1. `display_path(path, root)` attempts to call `project_path(path, root)`.
2. If `project_path` returns a valid path, that path is returned; otherwise, the original `path` is returned.
3. A generic `Exception` catch ensures the original path is returned if any error occurs during resolution.

## Changing it
### Changing the directory search order
1. Modify the `_PREFERRED` tuple in `src/ai/modules/knowledge/project_paths.py` to change the order of prioritized search directories (e.g., changing `("src", "lib", "app", "source")`).
2. Update any calling code that relies on this specific search order if the change impacts expected resolution behavior.

## Contracts & pitfalls
- The function relies on `ai.tools.base.get_project_root` to correctly identify the project root.
- The search order is deterministic based on `_PREFERRED`, which dictates whether `<root>/<path>` is checked before `<root>/<subdir>/<path>`.
- Thread safety is maintained via `_lock` protecting access to `_found` and `_subdirs`.
- `_candidate_dirs` uses a specific sorting logic: directories not in `_PREFERRED` come first, then those in `_PREFERRED` sorted by their index in `_PREFERRED`, and finally lexicographically.

## Configuration
No configuration.
