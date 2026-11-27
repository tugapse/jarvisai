## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **KnowledgeStore** | [modules/knowledge/store.py](/modules/knowledge/store.py) |

The `KnowledgeStore` serves as the central, in-memory repository for all structural knowledge extracted from a codebase, encompassing both component summaries (from JSON contracts) and semantic documentation chunks (from Markdown files). Its primary responsibility is to unify these disparate data sources into a coherent, queryable knowledge graph and lexical index, allowing the agent to reason over the codebase structure.

This component acts as the core service layer for knowledge retrieval. It manages multiple `SourceState` instances, coordinating the ingestion, indexing, and querying of data. It integrates the `KnowledgeGraph` for structural traversal, the `LexicalIndex` for keyword search, and optionally, the `VectorIndex` for semantic search, providing a unified interface for agents to interact with the codebase knowledge.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `has_sources()` | Method | Checks if any knowledge sources have been loaded into the store. |
| `source_ids()` | Method | Returns a list of unique identifiers for all loaded knowledge sources. |
| `list_sources()` | Method | Returns a detailed summary dictionary for every loaded source, including counts of components, docs, and semantic readiness. |
| `has_source_path(path)` | Method | Determines if any loaded source matches the given file system path. |
| `add_source(spec, reload)` | Method | Loads or reloads a knowledge source based on a `SourceSpec`, performing file system traversal and initial ingestion. |
| `ingest_documents(source_id, documents)` | Method | Merges external documents (either component JSON or Markdown dicts) directly into an existing or new source state. |
| `remove_source(source_id)` | Method | Deletes a source and its associated indexes from the store. |
| `resolve_key(path, sources)` | Method | Maps a user-provided path string (e.g., file path or component name) to its canonical internal key. |
| `get_component(path, sources)` | Method | Retrieves the full structured record for a component identified by a path, including symbols, dependencies, and linked documentation. |
| `find_symbol(name, sources, limit)` | Method | Searches the graph for definitions matching a given symbol name, prioritizing exact matches. |
| `neighbors(path, direction, relation, sources)` | Method | Queries the knowledge graph to find related components or documents connected to a given path via specified relations. |
| `read_doc(path, section, sources, max_chars)` | Method | Retrieves documentation for a component, either providing an overview or the text of a specific section. |
| `mark_stale(path)` | Method | Flags a component as potentially outdated because its source file has been modified externally. |
| `clear_stale(path)` | Method | Removes the stale flag from a component, indicating its knowledge has been successfully regenerated. |
| `stale_keys()` | Method | Returns a sorted list of all component keys currently marked as stale. |
| `is_stale(key)` | Method | Checks if a specific component key is currently flagged as stale. |
| `search(query, top_k, sources)` | Method | Executes a hybrid search combining BM25 keyword matching and vector similarity across all indexed items, returning ranked, grouped results. |
| `stats()` | Method | Returns a dictionary containing operational statistics about the current state of the knowledge store. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The store maintains several internal data structures: `_sources` (holding `SourceState`), `_components`, `_docs_by_key`, and the `KnowledgeGraph`. When data is added or modified, `_rebuild()` is called, which reconstructs the entire graph, updates the lexical index (`LexicalIndex`), and prepares the item list (`_items`). Search operations utilize a Reciprocal Rank Fusion (RRF) approach to combine results from the keyword index and the vector index.
- **Side Effects:** The component interacts heavily with the filesystem during `add_source` (reading JSON and Markdown files) and when initializing `VectorIndex` (writing to ChromaDB). It spawns background threads (`_schedule_vector_sync`) for asynchronous vector index synchronization.
- **Error Handling:** File loading errors during `add_source` are caught and logged into the `SourceState.errors` list. The vector indexing process handles `ImportError` if the vector engine is unavailable, falling back to keyword search.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `math`, `os`, `re`, `threading`, `time`, `collections.Counter`, `dataclasses`, `typing`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.modules.knowledge.docs_loader](/ai/modules/knowledge/docs_loader.py), [ai.modules.knowledge.graph](/ai/modules/knowledge/graph.py), [ai.modules.knowledge.schema](/ai/modules/knowledge/schema.py), [ai.modules.knowledge.sources](/ai/modules/knowledge/sources.py), [ai.modules.knowledge.tools](/ai/modules/knowledge/tools.py), `ai.modules.vector_memory.vector_memory` (used internally by `VectorIndex`).