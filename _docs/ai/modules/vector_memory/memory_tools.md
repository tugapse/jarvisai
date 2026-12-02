## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MemoryTools | [ai/modules/vector_memory/memory_tools.py](/ai/modules/vector_memory/memory_tools.py) |

This component provides a service-oriented toolset designed to manage an agent's long-term memory. Its primary responsibility is to act as the interface between the active agent and a persistent ChromaDB vector store, allowing the agent to both store and recall critical information gathered during its operation.

MemoryTools serves as a high-level service layer within the application architecture. It aggregates specific memory functions—such as `query_memory`, `remember`, and `trigger_reflection`—and exposes them as callable tools. These tools rely on an injected instance of `VectorMemory` to interact with the underlying persistence layer, fitting into the broader service/tool execution pattern defined by [ai/tools/category.py](/ai/tools/category.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MemoryTools` | Class | A toolset for managing long-term memory, inheriting from [ai/tools/category.py](/ai/tools/category.md). |
| `query_memory` | Method | Recalls facts from long-term memory based on a query string. Accepts `query`, `top_k`, and `kind`. Returns a dictionary containing results or an error status. |
| `remember` | Method | Saves a durable fact into long-term memory. Accepts `fact`, `kind`, and other potential content parameters. Returns a status indicating success or failure. |
| `trigger_reflection` | Method | Triggers a reflection cycle, archiving a summary of recent learning into long-term memory. Returns a status message. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class initializes by requiring a `vector_memory_instance`. The public methods delegate the core logic to this instance. `query_memory` handles input validation and parameter extraction before calling `vector_memory.search()`. `remember` validates the input fact and calls `vector_memory.add_memory()`. `trigger_reflection` calls `vector_memory.trigger_reflection()`.
- **Side Effects:** Interacts with the external state managed by the injected `vector_memory` instance (which implies interaction with a persistent store like ChromaDB).
- **Error Handling:** All public methods wrap their core execution in `try...except` blocks, catching general `Exception`s. If the `vector_memory` instance is not provided, the methods immediately return a "FAILED" status indicating the memory is disabled.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai/functions.py](/ai/functions.md), [ai/tools/base.py](/ai/tools/base.md), [ai/tools/category.py](/ai/tools/category.md)
