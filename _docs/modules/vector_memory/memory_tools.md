## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MemoryTools | [modules/vector_memory/memory_tools.py](/modules/vector_memory/memory_tools.py) |

This component provides a service-oriented interface for managing an agent's long-term memory, acting as a wrapper around a persistent ChromaDB vector store. Its primary responsibility is to expose structured methods for agents to recall past information, store new facts, and trigger periodic knowledge consolidation.

It functions as a core service layer within the application architecture, bridging the agent's operational context with external, persistent knowledge storage. It relies on an injected `VectorMemory` instance to perform all persistence operations, allowing agents to leverage historical data across sessions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MemoryTools` | Class | Manages memory operations, inheriting from `ToolCategory`. |
| `get_category_tools()` | Method | Returns a list of all callable tools registered within this category. |
| `get_tools()` | Method | Returns a dictionary mapping tool names to their corresponding instance methods. |
| `query_memory()` | Method | Recalls relevant memory fragments from the vector store based on a query string, optionally filtering by kind and limiting results. |
| `remember()` | Method | Saves a new, durable fact into the long-term memory, classifying it as a decision, user preference, or general fact. |
| `trigger_reflection()` | Method | Executes a memory consolidation cycle, archiving recent learnings into the long-term memory store. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class implements several methods that delegate operations to the injected `self.vector_memory` instance. `query_memory` handles parameter parsing (query, top_k, kind) before calling `search`. `remember` validates the input fact and calls `add_memory`. `trigger_reflection` calls the dedicated reflection method on the memory instance.
- **Side Effects:** Interacts with the external state managed by the `VectorMemory` instance (which implies database interaction/network calls for ChromaDB). It also calls `func.log` and `func.error` for logging purposes.
- **Error Handling:** All public methods include `try...except` blocks to catch exceptions during memory operations, returning a standardized dictionary status (`"FAILED"`) containing the error message if the underlying memory service fails or if required parameters are missing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai.functions](/ai/functions.py), [ai.tools.base](/ai/tools/base.py), [ai.tools.category](/ai/tools/category.py)