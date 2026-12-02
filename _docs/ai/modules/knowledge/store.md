## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeStore | [src/ai/modules/knowledge/store.py](/src/ai/modules/knowledge/store.py) |

This component serves as the central, in-memory knowledge base for the agent, aggregating structural knowledge derived from code components (JSON contracts) and semantic knowledge from documentation (Markdown files). Its primary responsibility is to ingest, index, and provide unified access to this knowledge, supporting both precise keyword lookups (lexical search) and conceptual retrieval (vector search).

The `KnowledgeStore` acts as the core service layer for knowledge retrieval within the application architecture. It manages multiple `SourceState` objects, which hold the parsed components and documents. It orchestrates the construction of the `KnowledgeGraph` using data from [ai/modules/knowledge/schema.py](/ai/modules/knowledge/schema.md) and maintains searchable indexes via `LexicalIndex` and `VectorIndex`, allowing other services like the agent logic to query knowledge using methods like [KnowledgeStore.search](/src/ai/modules/knowledge/store.py).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `has_sources()` | Function | Checks if the store contains any loaded sources. |
| `source_ids()` | Function | Returns a list of IDs for all currently loaded sources. |
| `list_sources()` | Function | Returns a summary dictionary for every loaded source. |
| `has_source_path(path)` | Function | Determines if any loaded source corresponds to the given absolute path. |
| `add_source(spec, reload)` | Function | Loads or reloads a source directory or file based on a `SourceSpec`. |
| `ingest_documents(source_id, documents)` | Function | Feeds raw documents (JSON or Markdown) directly into a specified source ID. |
| `remove_source(source_id)` | Function | Deletes a source from the knowledge base and associated indexes. |
| `get_component(path, sources)` | Function | Retrieves the full record of a component matching the given path, including dependencies and linked documentation. |
| `find_symbol(name, sources, limit)` | Function | Searches the graph to find definitions for a symbol by name, supporting exact and partial matches. |
| `neighbors(path, direction, relation, sources)` | Function | Retrieves graph neighbors (what a component uses or what uses it) for a given path. |
| `read_doc(path, section, sources, max_chars)` | Function | Retrieves documentation for a component, either an overview or the text of a specific section. |
| `mark_stale(path)` | Function | Flags a component as potentially outdated due to external modification. |
| `clear_stale(path)` | Function | Removes the stale flag from a component. |
| `stale_keys()` | Function | Returns a sorted list of all currently flagged stale component keys. |
| `is_stale(key)` | Function | Checks if a specific component key is marked as stale. |
| `search(query, top_k, sources)` | Function | Performs a hybrid search (BM25 + vector) across all indexed items, returning ranked results grouped by component. |
| `stats()` | Function | Returns a dictionary containing operational statistics about the knowledge store. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The store maintains two primary indexes: a lexical index (`LexicalIndex`) built using BM25 over tokenized text, and a vector index (`VectorIndex`) storing embeddings for semantic search. Knowledge is built by parsing component JSONs (using [ai/modules/knowledge/schema.py](/ai/modules/knowledge/schema.md)) and Markdown files (using [ai/modules/knowledge/docs_loader.py](/ai/modules/knowledge/docs_loader.md)). The `_rebuild` method synchronizes the `KnowledgeGraph` based on all loaded components and documents, linking them via structural and reference edges. Search results are fused using Reciprocal Rank Fusion (RRF) to combine keyword and vector scores.
- **Side Effects:** The component interacts with the filesystem when calling `add_source` (reading `.json` and `.md` files) and when initializing `VectorIndex` (which interacts with ChromaDB via [ai/modules/vector_memory/vector_memory.py](/ai/modules/vector_memory/vector_memory.md)). It also spawns background threads (`threading.Thread`) for incremental vector synchronization if `background` is true.
- **Error Handling:** File loading errors during `add_source` are caught and logged into the `SourceState.errors` list. Parsing errors during component ingestion are caught and recorded. Vector index failures are caught, logging a warning and disabling vector search for that source.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `math`, `os`, `re`, `threading`, `time`, `collections`, `dataclasses`, `typing`.
- **Internal:** [ai/functions.py](/ai/functions.md), [ai/modules/knowledge/docs_loader.py](/ai/modules/knowledge/docs_loader.md), [ai/modules/knowledge/graph.py](/ai/modules/knowledge/graph.md), [ai/modules/knowledge/schema.py](/ai/modules/knowledge/schema.md), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.md), [ai/modules/knowledge/tools.py](/ai/modules/knowledge/tools.md), [ai/modules/vector_memory/vector_memory.py](/ai/modules/vector_memory/vector_memory.md).
