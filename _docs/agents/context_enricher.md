## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ContextEnricher | [agents/context_enricher.py](/agents/context_enricher.py) |

This component is responsible for augmenting an agent's operational payload by injecting relevant, pre-computed knowledge and long-term memory snippets. Its primary goal is to provide the agent with immediate context—such as relevant project components or past decisions—so it can begin tasks from an informed state rather than having to re-discover foundational information.

ContextEnricher acts as a service layer within the agent execution pipeline. It consumes inputs like the current task, agent identity, and results from tool executions. It queries the [KnowledgeStore](/ai/modules/knowledge/project_paths.md) and [VectorMemory](/ai/modules/memory.md) to build context blocks, which are then merged into the agent's payload before execution proceeds.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `paths_from_params` | Function | Extracts file paths from a dictionary of tool call parameters, checking keys like "path", "filepath", "file", "paths", or "files". |
| `touched_files` | Function | Analyzes a list of tool results to return a list of the most recent, distinct file paths that were read or written to, up to a specified limit. |
| `ContextEnricher` | Class | Manages the enrichment process, holding references to the knowledge and memory stores. |
| `ContextEnricher.active` | Property | Returns a boolean indicating if the enricher is configured to inject context (i.e., if knowledge or memory components are active). |
| `ContextEnricher.enrich` | Method | Takes a payload, agent name, task, and optional tool results/allowed sources, calculates necessary context blocks, updates the payload in place, and returns the modified payload. |
| `ContextEnricher.invalidate` | Method | Clears the internal cache of the enricher, forcing recalculation of context on the next call. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `enrich` method uses a composite key (agent, task, touched files, staleness status, allowed sources) to check a thread-safe internal cache. If no cached blocks exist, it calls private methods to generate knowledge blocks (based on task relevance and file proximity) and memory blocks (based on task similarity to stored memories). The knowledge block generation respects a character budget (`max_chars`) and prioritizes relevance, while memory blocks are filtered by a minimum relevance score.
- **Side Effects:** Reads from the state managed by the injected `knowledge` and `ltm` objects. It mutates the input `payload` dictionary when context blocks are successfully generated and added.
- **Error Handling:** The `enrich` method wraps calls to `_knowledge_blocks` and `_memory_block` in `try...except` blocks, logging exceptions via `ai.functions.debug` but ensuring the method never raises an error, fulfilling the "Never raises" contract.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `threading`, `typing`
- **Internal:** [ai.functions](/ai/functions.py), [ai.modules.knowledge.project_paths](/ai/modules/knowledge/project_paths.md)