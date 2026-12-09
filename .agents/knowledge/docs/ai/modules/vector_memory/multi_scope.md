# MultiScopeMemory (`src/ai/modules/vector_memory/multi_scope.py`)

This file manages a unified, read-mostly view across multiple long-term memory collections, encompassing a global scope and distinct scopes for various projects.

## Look here to
- How to find the correct memory scope label for a given project name or path.
- Where to implement logic for reading or writing to a specific project's memory collection.
- How to ensure that memory retrieval searches across all relevant project scopes simultaneously.
- What the system considers a "fact" versus an automatic memory that should be ignored.
- How to resolve memory IDs across different scopes when updating or superseding old memories.

## Not here
- The underlying database connection logic: handled by `get_chroma_client` ([ai/modules/vector_memory/vector_memory.md]).
- The definition of memory types: defined in `ai/tools/memory/tools.py` ([ai/tools/memory/tools.md]).
- The list of known project paths: derived from `KnowledgeRegistry` ([ai/modules/knowledge/registry.md]) and `AgentSessionManager` ([ai/agents/session_manager.md]).
- The specific logic for memory content formatting: handled by `memory_label` ([ai/tools/memory/tools.md]).

## How it works
### Initialization and Scope Discovery
1. `MultiScopeMemory.__init__` is called, which first calls `known_project_paths()` to gather all potential project directories.
2. `project_labels(paths)` is called to map these paths to internal labels.
3. `_open_existing()` is called to iterate through all collections in the database via `get_chroma_client(self.db_path)`.
4. For each collection, it attempts to determine its `scope_key` (global, project:, or other) and corresponding `label`.
5. If the collection is valid and not a throwaway session scope, it is instantiated as a `VectorMemory` object via `_memory()` and added to `self.scopes` and `self.scope_keys`.

### Searching Across Scopes
1. `search()` is called with a query and optional `project`.
2. If `project` is specified, `resolve_project(project)` is used to find the target `label`, and only that memory is selected.
3. Otherwise, all memories in `self.scopes` are selected.
4. The function iterates over the selected memories, calling `memory.search()` on each one.
5. All resulting hits are collected, augmented with their `project` label, and sorted by score before returning the top K.

### Writing Memory
1. `add_memory()` or `remember()` calls `_writable(project)` to determine the correct `VectorMemory` instance to write to.
2. `_writable()` checks if the target scope is already open; if not, it constructs the necessary `scope_key` (e.g., "project:<path>") and opens the memory instance on demand.
3. The underlying `memory.add_memory()` or `memory.remember()` is called on the determined instance.

## Changing it
### Modifying how project paths are discovered
1. Modify `known_project_paths()` to include new sources for project paths.
2. Ensure any new source respects the error handling structure using `func.debug()` to prevent pipeline failure.
3. If a new path source requires specific data structures, update the logic within `known_project_paths()` to correctly extract paths.

### Changing the criteria for opening existing collections
1. Modify `_open_existing()` to change the logic for identifying a scope key from a collection's metadata.
2. Adjust the checks for `scope_key.startswith("session:")` or the logic for assigning `OTHER_LABEL` to change how collections are categorized.
3. If the collection name format changes, update the logic that checks `if name in by_name:`.

## Contracts & pitfalls
- Writing only occurs for facts explicitly stated via `remember` or `add_memory` if the `memory_type` is in `REMEMBER_KINDS`. Automatic memories are dropped.
- When using `remember()`, if an ID in `replaces` exists in another scope, the system attempts to supersede it there too, which relies on the other scope's ability to resolve IDs.
- The `resolve_project()` method relies on both the internal `self.labels` map and the labels present in `self.scopes` to find a match; ensure consistency if labels are manually manipulated.
- The `_open_existing()` logic for "other" collections is sensitive to the order of discovery; the first one found is labeled `other`, the second `other-2`, etc.

## Configuration
No configuration.
