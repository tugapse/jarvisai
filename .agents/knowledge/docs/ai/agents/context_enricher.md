# ContextEnricher (`src/ai/agents/context_enricher.py`)

This file is responsible for injecting a limited, pre-computed summary of project knowledge and long-term memory into an agent's payload at the start of a task.

## Look here to
- How to configure the character budget for knowledge blocks (`max_chars`)?
- Where is the logic to determine which files are considered "touched" based on tool results?
- How to control the inclusion of memory types like "decision" or "user_preference"?
- How to force a complete refresh of the context cache?
- How to check if the knowledge store is active and ready to provide context?

## Not here
- The actual implementation of knowledge searching or memory retrieval: handled by `ai.modules.knowledge.project_paths` and `ai.modules.vector_memory.vector_memory`.
- The definition of file tools: listed in `FILE_TOOLS_READ` and `FILE_TOOLS_WRITE`.
- The core agent execution loop: this component only enriches the payload passed to the agent.

## How it works
### Enriching the Agent Payload
1. The `enrich` method is called with the `payload`, `agent`, `task`, `tool_results`, and optional `allowed_sources`.
2. It first checks if the `task` is non-empty and if the `ContextEnricher` is `active`. If not, the original `payload` is returned immediately.
3. `touched_files` is called on `tool_results` to determine the most recent distinct files involved in tool calls.
4. A cache key is constructed using `(agent, task, tuple(files), stale, tuple(allowed_sources))`.
5. The cache is checked under a lock. If no blocks exist, the process proceeds to generate them.
6. `_knowledge_blocks` is called to generate `relevant_components` and `related_to_touched_files` using the knowledge store. If this fails, a debug message is logged via `ai.functions.debug`.
7. `_memory_block` is called to generate `long_term_memory` from the vector memory. If this fails, a debug message is logged via `ai.functions.debug`.
8. The generated blocks are merged into the `payload` using `payload.update(blocks)`.
9. The resulting payload is returned.

### Cache Invalidation
1. The `invalidate` method is called to clear the internal `_cache` dictionary under a lock.

## Changing it
### Adjusting Knowledge Block Generation
1. Modify `_knowledge_blocks` to change how `relevant_components` are formatted (e.g., changing the inclusion of symbols or sections).
2. Update the logic within `_knowledge_blocks` to alter the budget calculation or the iteration over `kb.search`.
3. Ensure that if `kb.search` fails, the fallback behavior (logging via `func.debug`) is acceptable for the new logic.

### Modifying Memory Block Selection
1. Change the filtering or sorting logic within `_memory_block` to prioritize different memory types or scores.
2. Adjust the `top_k` values used in the initial `ltm.search` call within `_memory_block`.
3. If changing the memory retrieval logic, ensure the `TypeError` handling in `_memory_block` remains robust.

## Contracts & pitfalls
- The `enrich` method guarantees it never raises an exception; failures in knowledge or memory lookups are caught and logged via `func.debug`.
- The cache key relies on `tuple(sorted(k for k in files if self.knowledge is not None and self._is_stale(k)))` for stale files; changes to file path representation could break cache hits.
- The `_knowledge_blocks` logic relies on `display_path` from `ai.modules.knowledge.project_paths` to correctly format paths.
- The `_memory_block` relies on `memory_date` from `ai.modules.vector_memory.vector_memory` for date formatting.

## Configuration
No configuration.
