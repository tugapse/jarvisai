## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeTools | /modules/knowledge/tools.py |

This component provides a collection of callable tools that interface directly with a `KnowledgeStore`. Its primary responsibility is to expose structured methods—such as searching knowledge, retrieving component details, and updating the knowledge base—to an agent orchestrator. It manages the scope of these tools, ensuring that agents only interact with knowledge sources permitted for their current execution context.

Architecturally, `KnowledgeTools` acts as a service layer wrapper around the `KnowledgeStore`. It implements the `ToolCategory` interface, allowing the orchestrator to dynamically retrieve both build tools (like `ingest_knowledge`) and query tools (like `search_knowledge`) based on whether knowledge sources have been loaded. This separation of concerns allows for controlled, context-aware knowledge retrieval during agent execution.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeTools.__init__` | Method | Initializes the tool set with a specific `store` instance. |
| `KnowledgeTools.get_category_tools` | Method | Builds and returns a list of all available tools, conditionally including query tools only if sources are present. |
| `KnowledgeTools.set_scope` | Method | Sets the thread-local list of allowed sources for the current execution context. |
| `KnowledgeTools.scope` | Property | Retrieves the thread-local list of allowed sources. |
| `KnowledgeTools.set_llm` | Method | Sets the thread-local LLM instance used for knowledge generation within this thread. |
| `KnowledgeTools.llm` | Property | Retrieves the thread-local LLM instance. |
| `KnowledgeTools.get_tools` | Method | Returns a dictionary of tools that read from the knowledge base, available only when sources are loaded. |
| `KnowledgeTools.get_build_tools` | Method | Returns a dictionary of tools responsible for creating or loading knowledge, available always. |
| `KnowledgeTools.search_knowledge` | Method | Searches the project knowledge base by meaning across components and documentation. |
| `KnowledgeTools.get_component` | Method | Retrieves a detailed "knowledge card" for a specific source file, including its dependencies and structure. |
| `KnowledgeTools.knowledge_neighbors` | Method | Navigates the dependency graph to find files that use a given file (in) or that a given file uses (out). |
| `KnowledgeTools.find_symbol` | Method | Locates the definition, signature, and path of a specified symbol (class, function, variable) within the knowledge base. |
| `KnowledgeTools.read_doc` | Method | Reads the documentation for a file, either providing an overview or a specific section's text. |
| `KnowledgeTools.ingest_knowledge` | Method | Loads new knowledge into the store from a specified folder or file, parsing source entries. |
| `KnowledgeTools.knowledge_status` | Method | Reports the completeness and currency of the knowledge base, listing missing, outdated, or changed files. |
| `KnowledgeTools.update_knowledge` | Method | Triggers the generation or refresh of the knowledge base for specified files using the configured LLM. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class manages thread-local state (`_scope`) to isolate execution contexts. Tool methods implement specific logic: `search_knowledge` queries the store using a derived query string; `get_component` fetches structured metadata; `knowledge_neighbors` queries dependency relationships; `ingest_knowledge` uses `parse_source_entry` to validate and add sources; and `update_knowledge` delegates batch processing to the store's service using the thread-local LLM.
- **Side Effects:** Reads from the filesystem via `ingest_knowledge` (when calling `parse_source_entry` and `self.store.add_source`). Mutates the internal state of the `KnowledgeStore` when calling `add_source` or `service.build`.
- **Error Handling:** All tool methods wrap external calls (e.g., `self.store.search`, `service.build`) in `try...except` blocks, returning structured failure dictionaries (`{"status": "FAILED", ...}`) upon exceptions. `search_knowledge` specifically handles missing query parameters and type conversion errors for `top_k`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `typing`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.modules.knowledge.project_paths.display_path](/ai/modules/knowledge/project_paths.py), [ai.tools.base.tool](/ai/tools/base.py), [ai.tools.category.ToolCategory](/ai/tools/category.py), [ai.modules.knowledge.sources.parse_source_entry](/ai/modules/knowledge/sources.py), [ai.tools.base.get_project_root](/ai/tools/base.py).