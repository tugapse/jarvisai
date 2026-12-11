# KnowledgeStore (`src/ai/modules/knowledge/store.py`)

This file manages the agent's structural knowledge base, integrating component summaries, symbol definitions, and markdown documentation into an in-memory graph, supporting both keyword and semantic search.

## Look here to
- How to load or reload a knowledge source directory or file using `add_source`.
- Where to inject new documents directly into the knowledge base via `ingest_documents`.
- How to query for a specific component's full details, including dependencies and documentation, using `get_component`.
- How to find the definition location of a specific class or function using `find_symbol`.
- How to perform a hybrid search across all indexed knowledge using `search`.
- How to flag a component as potentially stale after agent modification using `mark_stale`.

## Not here
- The specific structure of component JSON or symbol JSON contracts: defined in [ai/modules/knowledge/schema.md](/ai/modules/knowledge/schema.md).
- The implementation details of the vector database connection: handled by [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The process of walking directories and filtering files: implemented in the private `_walk` method.
- The logic for mapping user paths to internal keys: handled by `resolve_key`.

## How it works
### Loading a Source
1. Call `add_source(spec)`: Checks if the path exists. If new or reload is true, it iterates over files found by `_walk`.
2. For each file, `_load_file` determines if it's JSON or Markdown.
3. If JSON, it calls `_add_component` or `_add_symbols` based on schema checks.
4. If Markdown, it calls `_add_doc`.
5. After loading, `_rebuild` is called to construct the graph, lexical index, and internal mappings.
6. `_schedule_vector_sync` is called to begin background indexing if vectors are enabled.

### Ingesting Documents
1. Call `ingest_documents(source_id, documents)`: Iterates through provided documents.
2. Based on `looks_like_component`, `looks_like_symbols`, or presence of `path`/`content`, it calls `_add_component`, `_add_symbols`, or `_add_doc` respectively.
3. After ingestion, `_rebuild` is called, and vector sync is scheduled.

### Hybrid Search
1. Call `search(query)`: First, `_lex.search(query)` runs BM25 keyword search. Second, `_vector_hits(query)` runs semantic search against available vector indexes.
2. Results from both searches are fused using Reciprocal Rank Fusion (RRF) into the `fused` dictionary.
3. The fused results are grouped by their component key (`_group_key`).
4. Each group is scored, and the final list is returned, ranked by the combined score.

## Changing it
### Modifying Source Loading Behavior
1. Change the `SKIP_DIRS` set in `src/ai/modules/knowledge/store.py` to exclude or include specific directories during file discovery.
2. Adjust the file extensions checked in `_walk` if new file types need to be indexed.
3. Modify the logic within `_load_file` to handle new file formats or parsing exceptions differently.

### Altering Graph Construction Logic
1. Modify the logic inside `_rebuild` to change how relationships are formed (e.g., changing `STRUCTURAL` to a new relation type).
2. Adjust the symbol node creation in `_rebuild` to include or exclude fields from `SYMBOL_DETAILS` when adding nodes.
3. Change the component key resolution logic in `_component_key` to alter how name clashes are resolved between files.

## Contracts & pitfalls
- The system relies on `ai/modules/knowledge/schema.py` contracts (`looks_like_component`, `looks_like_symbols`) to correctly classify ingested JSON data.
- `_rebuild` must be called after any modification to `_sources` to ensure the graph and indices are consistent.
- `_lock` must be held for all read/write operations on `_sources`, `_components`, `_items`, etc., to maintain thread safety.
- Vector indexing relies on `ai/modules/vector_memory/vector_memory.py` being available; if not, semantic search is disabled and keyword search is used.
- The `_component_key` logic dictates that if a bare name clashes, the component key switches to the full file key to maintain uniqueness.

## Configuration
No configuration.
