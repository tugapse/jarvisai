# MultiScopeMemory (`src/ai/modules/vector_memory/multi_scope.py`)

This file manages a unified, read-mostly view over the long-term memory collections across all known projects and a global scope, acting as an orchestrator for memory access.

## Look here to
- determine which project paths are considered for memory scope discovery (`known_project_paths`).
- understand how existing ChromaDB collections are mapped to specific project labels during initialization (`_open_existing`).
- find the correct memory scope label for a given project name or path (`resolve_project`).
- implement a new memory type that should be persisted across multiple projects.
- modify the logic for how memory hits are merged and scored when searching across scopes (`search`).
- change the default behavior for handling unknown or unclassified memory collections (`_open_existing`).

## Not here
- The low-level database interaction or ChromaDB client management is handled by `ai/modules/vector_memory/vector_memory.py` ([ai/modules/vector_memory/vector_memory.md]).
- The definition of memory kinds (`REMEMBER_KINDS`) is in `ai/modules/vector_memory/memory_tools.py` ([ai/modules/vector_memory/memory_tools.md]).
- The logic for identifying project paths from the knowledge registry is in `ai/modules/knowledge/registry.py` ([ai/modules/knowledge/registry.md]).
- The specific tools exposed by this memory system are defined in `ai/modules/vector_memory/memory_tools.py` ([ai/modules/vector_memory/memory_tools.md]).

## How it works
### Initialization and Scope Discovery
1. `MultiScopeMemory.__init__` is called, determining the set of relevant project paths by calling `known_project_paths()`.
2. `known_project_paths()` attempts to gather paths from `ai/modules/knowledge/registry.py` and `ai/agents/session_manager.py`.
3. `MultiScopeMemory.__init__` then calls `self._open_existing()` to load existing collections.
4. `_open_existing()` connects to ChromaDB via `get_chroma_client(self.db_path)` and iterates through collections, mapping them to known project labels or assigning them to `OTHER_LABEL`.
5. For each valid collection, a `VectorMemory` instance is created via `self._memory()` and stored in `self.scopes`.

### Searching Across Scopes
1. `MultiScopeMemory.search()` is called with a query.
2. If a `project` is specified, `resolve_project()` is used to find the corresponding `label`, and only that scope is selected.
3. If no `project` is specified, all scopes in `self.scopes` are selected.
4. The function iterates over the selected memories, calling `memory.search()` on each.
5. All returned hits are collected, augmented with the source `label` (project), and then sorted by score before returning the top K.

### Adding or Modifying Memory
1. `MultiScopeMemory.add_memory()` or `MultiScopeMemory.remember()` is called.
2. `_writable(project)` is called to ensure the correct `VectorMemory` instance is available for writing. This method either retrieves an existing scope or creates a new one on demand.
3. The underlying `memory.add_memory()` or `memory.remember()` is called on the retrieved scope's `VectorMemory` instance.
4. `remember()` includes logic to check for superseded IDs across other scopes if the write operation indicates conflicts.

## Changing it
### Modifying which projects are tracked
1. Update the logic within `known_project_paths()` to include new sources for project paths.
2. If a new source is added, ensure error handling (like the `try...except` blocks) is robust.
3. If the new source requires specific configuration, update the `__init__` signature or configuration reading.

### Changing how unknown collections are labeled
1. Modify the `else` block within `_open_existing()` to change how `scope_key` and `label` are assigned when a collection does not match known patterns.
2. If the fallback logic needs to change, update the assignment of `OTHER_LABEL` or the dynamic naming convention.

## Contracts & pitfalls
- Writing facts must use `memory_type` values present in `REMEMBER_KINDS` (defined in `ai/modules/vector_memory/memory_tools.py`).
- `remember()` relies on `resolve_ids` and `supersede` methods on other scopes to correctly handle cross-scope updates; failure here can lead to stale data.
- The `search` method merges results by score; the final returned list is truncated to `top_k` after merging.
- Session scopes (`session:<id>`) are explicitly ignored during loading and are not available for writing.

## Configuration
No configuration.
