## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MultiProjectKnowledge | /ai/modules/knowledge/multi.py |

This component is responsible for aggregating and providing a unified, read-only view of the knowledge extracted from multiple distinct projects within the system. It solves the problem of needing a single interface to query across an entire repository structure, where different projects might have overlapping file paths or names. It achieves this by maintaining separate `KnowledgeStore` instances for each registered project, keyed by a unique label.

This component functions as a high-level service layer within the application architecture. It orchestrates the interaction between individual project knowledge stores, allowing agents to perform global operations like searching, finding neighbors, or retrieving documentation across all known projects via the `MultiProjectKnowledge` class and its associated `MultiKnowledgeTools`. It relies heavily on the [KnowledgeRegistry](/ai/modules/knowledge/registry.md) to discover projects and the [KnowledgeStore](/ai/modules/knowledge/store.md) to hold the actual data for each project.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `project_labels` | Function | Generates a dictionary mapping project paths to short, unique labels, handling name collisions using the registry slug. |
| `MultiProjectKnowledge` | Class | Provides a unified interface to query knowledge across multiple projects. |
| `MultiProjectKnowledge.from_registry` | Class Method | Loads all registered sources from the [KnowledgeRegistry](/ai/modules/knowledge/registry.md) into a new `MultiProjectKnowledge` instance. |
| `MultiProjectKnowledge.projects` | Method | Returns a list detailing each loaded project, including its label, path, and component/documentation statistics. |
| `MultiProjectKnowledge.resolve_project` | Method | Determines the canonical label associated with a given project name or path. |
| `MultiProjectKnowledge.has_sources` | Method | Checks if any knowledge stores have been successfully loaded. |
| `MultiProjectKnowledge.stats` | Method | Aggregates statistics (total projects, total components) across all managed knowledge stores. |
| `MultiProjectKnowledge.list_sources` | Method | Returns a comprehensive list of all sources across all projects, tagged with their respective project label. |
| `MultiProjectKnowledge.search` | Method | Executes a knowledge search query across all projects, returning ranked results. |
| `MultiProjectKnowledge.neighbors` | Method | Finds files that use or are used by a given path, potentially across multiple projects. |
| `MultiProjectKnowledge.get_component` | Method | Retrieves the detailed component card for a specific file path. |
| `MultiProjectKnowledge.read_doc` | Method | Reads documentation for a specified file, optionally targeting a specific section. |
| `MultiProjectKnowledge.find_symbol` | Method | Searches for a defined symbol (class, function, etc.) across all projects. |
| `MultiProjectKnowledge.resolve_key` | Method | Resolves a path key; currently returns `None` as no editing is performed in this mode. |
| `MultiProjectKnowledge.is_stale` | Method | Checks if a given key is stale; currently returns `False`. |
| `MultiProjectKnowledge.mark_stale` | Method | Marks a path as stale; currently returns `False`. |
| `MultiProjectKnowledge.stale_keys` | Method | Returns a list of keys marked as stale; currently returns an empty list. |
| `MultiKnowledgeTools` | Class | Wraps `MultiProjectKnowledge` to expose knowledge-related functions as callable tools for the agent. |
| `MultiKnowledgeTools.list_projects` | Method | Tool implementation to list all available projects. |
| `MultiKnowledgeTools.search_knowledge` | Method | Tool implementation to search the knowledge base by query. |
| `MultiKnowledgeTools.get_component` | Method | Tool implementation to retrieve the knowledge card for a specific file. |
| `MultiKnowledgeTools.knowledge_neighbors` | Method | Tool implementation to navigate the dependency graph for a file. |
| `MultiKnowledgeTools.find_symbol` | Method | Tool implementation to locate definitions of a specific symbol. |
| `MultiKnowledgeTools.read_doc` | Method | Tool implementation to read documentation for a specific file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `MultiProjectKnowledge` class aggregates data by iterating over all projects discovered via the [KnowledgeRegistry](/ai/modules/knowledge/registry.md). It uses `project_labels` to ensure unique identification across projects. Search and navigation methods (`search`, `neighbors`, `get_component`, `read_doc`) delegate the core logic to the respective project's `KnowledgeStore` instance, then merge and annotate the results with project-specific metadata (label, path).
- **Side Effects:** The `from_registry` class method performs file system interaction (implicitly via `KnowledgeStore.add_source`) and logging via `ai.functions` when sources are missing or fail to load.
- **Error Handling:** `from_registry` catches `FileNotFoundError` and general `Exception` during source loading, logging warnings or errors via `ai.functions` instead of halting initialization. The tool methods handle missing parameters or unknown projects by returning structured failure dictionaries.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `os`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/modules/knowledge/project_paths.md](/ai/modules/knowledge/project_paths.md), [ai/modules/knowledge/registry.md](/ai/modules/knowledge/registry.md), [ai/modules/knowledge/store.md](/ai/modules/knowledge/store.md), [ai/modules/knowledge/tools.md](/ai/modules/knowledge/tools.md), [ai/tools/base.md](/ai/tools/base.md)
