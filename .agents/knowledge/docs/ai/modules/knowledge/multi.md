# MultiProjectKnowledge (`src/ai/modules/knowledge/multi.py`)

This file aggregates knowledge from multiple distinct projects, providing a unified, read-only interface for knowledge querying across the entire repository structure.

## Look here to
- How do I load the knowledge base for all registered projects using `from_registry`?
- How can I find the label associated with a project name or path using `resolve_project`?
- What is the flow for searching across all projects using `search`?
- How do I get a summary card for a specific file across all projects using `get_component`?
- Where is the logic to determine if two projects sharing a folder name get unique labels?

## Not here
- The definition of a single project's knowledge store: see [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md).
- The mechanism for registering projects: see [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md).
- The logic for resolving file paths relative to a project root: see [ai/modules/knowledge/project_paths.md](/ai/modules/knowledge/project_paths.md).
- The implementation of the underlying tool structure: see [ai/tools/knowledge/tools.md](/ai/tools/knowledge/tools.md).

## How it works
### Loading the MultiProjectKnowledge Base
1. Call `MultiProjectKnowledge.from_registry(registry, db_path, use_vectors)`.
2. `KnowledgeRegistry` is used to get all project keys.
3. `project_labels` maps each project path to a unique label (folder name or registry slug).
4. For each project, `KnowledgeStore` is instantiated (using `db_path` and `use_vectors`).
5. `store.add_source(spec)` is called for every source specification; `FileNotFoundError` is logged as WARN, other exceptions are logged as ERROR.
6. If the store has sources, it is added to the internal `self.stores` dictionary under its calculated label.
7. The resulting `MultiProjectKnowledge` instance is returned.

### Searching Knowledge Across Projects
1. Call `search(query, top_k, sources, project)`.
2. `_selected(project)` determines which stores to query based on the optional `project` argument.
3. For each selected store, `store.search(query, top_k=top_k)` is executed.
4. Results are appended to `hits`, enriched with the project label and the absolute file path derived via `file_path`.
5. `hits` are sorted by score descending.
6. The top `max(1, top_k)` results are returned.

### Locating Knowledge in a Specific Project
1. Call `_locate(path, project, fn)` to find the first project matching the path/project criteria.
2. `split_path(path)` attempts to parse a project prefix (e.g., 'project:src/x.py').
3. If a prefix is found and resolvable via `resolve_project`, the project context is set.
4. `_first(project, fn)` iterates over selected stores, executing the provided function `fn(store)` until a non-null result is found, tracking all projects that also returned a result.
5. The result, along with the label, root path, and list of "also in" labels, is returned.

## Changing it
### Modifying how project labels are generated
1. Modify the `project_labels` function in `src/ai/modules/knowledge/multi.py`.
2. Adjust the logic for when `project_slug(p)` is used versus `os.path.basename(p.rstrip(os.sep))`.
3. Ensure any downstream consumers relying on the label format are updated if the change affects uniqueness or naming conventions.

### Changing the default behavior for loading knowledge stores
1. Modify the `MultiProjectKnowledge.from_registry` method in `src/ai/modules/knowledge/multi.py`.
2. Adjust the default values for `db_path` or `use_vectors` passed to `KnowledgeStore`.
3. If changing defaults, update any calling code that relies on the default behavior (e.g., in the orchestrator).

## Contracts & pitfalls
- Project paths are relative to the project root; shadowing occurs if two projects share a folder name unless `project_slug` is used.
- `search` merges scores across projects, prioritizing the highest score found in any single project.
- `resolve_project` performs case-insensitive matching against labels, folder names, and paths.
- `file_path` relies on `project_path` from [ai/modules/knowledge/project_paths.md](/ai/modules/knowledge/project_paths.md) to correctly construct absolute paths.
- The `resolve_key` method is currently a no-op and does not implement staleness resolution.

## Configuration
No configuration.
