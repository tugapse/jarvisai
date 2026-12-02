## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ContextEnricher | /ai/agents/context_enricher.py |

This component is responsible for augmenting the input payload of an agent with relevant contextual information derived from the project's knowledge base and long-term memory. Its primary function is to inject short, curated pointers—such as relevant component summaries and memories—into the agent's context, allowing it to operate with pre-existing knowledge rather than needing to re-discover information during execution.

ContextEnricher acts as a service layer within the broader application architecture, sitting between the execution flow and the agent's processing loop. It utilizes components like [ai/modules/knowledge/project_paths.md] for path resolution and relies on external memory stores (KnowledgeStore and VectorMemory) to populate fields like `relevant_components` and `long_term_memory` within the payload, which is then passed to the agent for decision-making.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ContextEnricher` | Class | Manages the enrichment process, caching results based on agent, task, and file history. |
| `ContextEnricher.active` | Property | Returns a boolean indicating if the enricher is configured to use knowledge or memory. |
| `ContextEnricher.enrich` | Method | Adds knowledge and memory blocks to the provided payload in place and returns the modified payload. |
| `ContextEnricher.invalidate` | Method | Clears the internal cache, forcing a recalculation of context blocks on the next call. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `enrich` method first determines if the context is stale based on the files touched by recent tool results. It then uses a cache keyed by agent, task, file history, and staleness status. If no cached result exists, it calls private methods to fetch knowledge blocks (using `kb.search` and `kb.neighbors`) and memory blocks (using `ltm.search`), respecting character budgets.
- **Side Effects:** The component reads state from the provided `knowledge` and `ltm` objects, which may involve file system or network interactions depending on their implementation. It mutates the input `payload` dictionary in place.
- **Error Handling:** The `enrich` method wraps calls to `_knowledge_blocks` and `_memory_block` in `try...except` blocks, logging any exceptions via `ai.functions.debug` and continuing execution without failing the enrichment process.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `typing`
- **Internal:** [ai/functions.md]
- **Internal:** [ai/modules/knowledge/project_paths.md]
