# KnowledgeStore (`src/ai/modules/knowledge/store.py`)

This file implements the in-memory knowledge base, aggregating structural knowledge from component JSON, symbol JSON, and Markdown documents across multiple sources.

## Look here to
- How to load or reload a specific knowledge source directory or file using `add_source`.
- What inputs are required to feed documents directly into the knowledge base via `ingest_documents`.
- How to retrieve a full component record, including dependencies and associated documentation, using `get_component`.
- Where to find the definition of a specific class, function, or method using `find_symbol`.
- How to query the knowledge base using a hybrid search across text and embeddings via `search`.
- How to check if a component is flagged as outdated by the agent using `is_stale`.

## Not here
- The specific schemas for component or symbol JSON objects are defined in [ai/modules/knowledge/schema.md](/ai/modules/knowledge/schema.md).
- The logic for embedding text into vectors is handled by the provider in [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The graph structure and relationship logic are managed by [ai/modules/knowledge/graph.md](/ai/modules/knowledge/graph.md).
- The definition of source types and specifications is in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).

## How it works
### Loading a Source
1. Call `add_source(spec)`: Checks if the path exists.
2. If new or reload is true, it walks the path using `_walk` to find `.json` and `.md` files.
3. For each file, `_load_file` is called:
    - If JSON, it checks `looks_like_component` or `looks_like_symbols` to call `_add_component` or `_add_symbols`.
    - If Markdown, it calls `_add_doc`.
4. The `SourceState` is updated, and `_rebuild` is called to update the internal graph and indexes.
5. `_schedule_vector_sync` is called to start background vector indexing if enabled.

### Ingesting Documents Directly
1. Call `ingest_documents(source_id, documents)`: Retrieves or creates the `SourceState` for `source_id`.
2. Iterates through `documents`:
    - If component JSON, calls `_add_component`.
    - If symbol JSON, calls `_add_symbols`.
    - If Markdown dict, calls `_add_doc`.
3. The `SourceState` is updated, `_rebuild` is called, and vector sync is scheduled.

### Hybrid Search Flow
1. Call `search(query)`: Determines allowed sources via `_allowed`.
2. Executes keyword search using `_lex.search(query, allowed)` to get lexical hits.
3. Executes vector search using `_vector_hits(query, allowed)` to get semantic hits (if vectors are ready).
4. Fuses results from both lists using Reciprocal Rank Fusion (RRF) into `fused`.
5. Groups hits by component key (`_group_key`) to aggregate results into final output structures.
6. Ranks the groups based on the fused score, normalizes the score, and returns the top results.

## Changing it
### Modifying Source Loading Behavior
1. Change the file extensions checked in `_walk` within `_source_summary` to include new file types.
2. Update the logic in `_load_file` to handle the new file type (e.g., parsing a new format).
3. Ensure the new file type can be correctly mapped to a `SourceState` using `_add_component`, `_add_symbols`, or `_add_doc`.

### Altering Search Weighting
1. Modify the `RRF_K` constant to change the decay rate of the Reciprocal Rank Fusion.
2. Adjust the weighting logic in `search` where `g["_extra"]` is calculated to change how corroborating hits influence the final score.

## Contracts & pitfalls
- The `_component_key` logic dictates how names are resolved when multiple files share a base name; changes here affect how `get_component` resolves ambiguity.
- The `_rebuild` method relies heavily on `path_key` and `file_key` from [ai/modules/knowledge/schema.md](/ai/modules/knowledge/schema.md) to correctly map nodes and relations.
- Vector indexing relies on `VectorIndex` and `ChromaDBProvider` being available; if `ImportError` occurs, semantic search is disabled, and the system falls back to keyword search.
- The `_stale` set must be managed correctly via `mark_stale` and `clear_stale` to reflect agent-side modifications accurately.

## Configuration
No configuration.
