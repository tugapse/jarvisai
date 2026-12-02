## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeTools | /src/ai/modules/knowledge/tools.py |

This component provides a suite of callable tools that interface directly with the `KnowledgeStore`. Its primary responsibility is to expose structured methods—such as searching documentation, retrieving component summaries, and navigating dependency graphs—that allow an agent to query the accumulated knowledge about the entire codebase. It acts as the primary interface for knowledge retrieval.

This class fits into the application's service layer, specifically as a specialized tool provider. It orchestrates interactions with the `KnowledgeStore` (which is passed during initialization) to provide context-aware operations. It relies on `ai/tools/base.py` for the `@tool` decorator and `ai/tools/category.py` for its base class, ensuring it integrates correctly into the agent's toolset alongside other components like [ai/agents/memory_manager.py](/ai/agents/memory_manager.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeTools` | Class | Tool callables bound to a KnowledgeStore. |
| `get_category_tools` | Method | Builds and returns a list of available tools, conditionally including query tools only when sources are loaded. |
| `set_scope` | Method | Sets the thread-local scope containing the list of sources visible to the current thread. |
| `scope` | Property | Returns the thread-local list of sources. |
| `set_llm` | Method | Sets the LLM instance used by knowledge updating functions within the current thread. |
| `llm` | Property | Returns the thread-local LLM instance. |
| `get_tools` | Method | Returns a dictionary of tools designed to read the knowledge base (e.g., `search_knowledge`). |
| `get_build_tools` | Method | Returns a dictionary of tools designed to create or load knowledge (e.g., `update_knowledge`). |
| `search_knowledge` | Method | Searches the project knowledge base by meaning, returning relevant components and documentation snippets. |
| `get_component` | Method | Retrieves the detailed "knowledge card" for a specific source file, including its structure and dependencies. |
| `knowledge_neighbors` | Method | Navigates the dependency graph to find files that use a given file (`in`) or that a given file uses (`out`). |
| `find_symbol` | Method | Locates the definition (signature, path) of a specific symbol (class, function, variable) within the knowledge base. |
| `read_doc` | Method | Reads the documentation for a specified file, either providing an overview or a specific section's text. |
| `ingest_knowledge` | Method | Loads new knowledge into the base from a specified folder or file, parsing source entries. |
| `knowledge_status` | Method | Reports the completeness and currency of the project's knowledge base, detailing missing or outdated files. |
| `update_knowledge` | Method | Generates or refreshes the project's knowledge base using the LLM for specified source files. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class manages thread-local state (`self._scope`) to isolate knowledge operations across concurrent requests. It distinguishes between "build tools" (which generate knowledge) and "query tools" (which read knowledge). Tools like `search_knowledge` utilize the `KnowledgeStore` to perform semantic lookups, while `update_knowledge` delegates generation tasks to a service layer, requiring an active LLM.
- **Side Effects:** The `ingest_knowledge` method reads from the filesystem and interacts with the `KnowledgeStore` to add sources. The `update_knowledge` method interacts with the LLM (via `self.llm`) to perform knowledge generation, which can involve external calls depending on the underlying service implementation.
- **Error Handling:** Methods frequently wrap calls to the `KnowledgeStore` or service layer in `try...except` blocks, returning standardized failure dictionaries (e.g., `{"status": "FAILED", "error": "..."}`) upon exceptions like `FileNotFoundError` or general `Exception`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `threading`, `typing`
- **Internal:** [ai/functions.py](/ai/functions.md), [ai/modules/knowledge/project_paths.py](/ai/modules/knowledge/project_paths.md), [ai/tools/base.py](/ai/tools/base.md), [ai/tools/category.py](/ai/tools/category.md), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.md)
