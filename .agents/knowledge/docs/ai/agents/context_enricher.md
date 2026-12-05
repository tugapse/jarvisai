# ContextEnricher (`src/ai/agents/context_enricher.py`)

This file is responsible for injecting a limited, pre-computed slice of project knowledge and long-term memory into an agent's payload at the start of a task.

## Look here to
- How to limit the character budget for knowledge blocks when enriching a payload?
- Where is the logic to determine which files are considered "touched" based on tool results?
- How to configure the `knowledge_top_k` or `ltm_top_k` parameters for context injection?
- How to force a complete refresh of the context cache for a specific agent/task combination?
- What are the criteria for marking a knowledge source as stale?

## Not here
- The actual implementation of knowledge searching or memory retrieval is handled by the knowledge store ([ai/modules/knowledge/project_paths.md]) and vector memory ([ai/modules/vector_memory/vector_memory.md]).
- The definition of file paths used by tools is handled by `paths_from_params` within this file, but the tool execution itself is external.
- The core agent execution loop that calls `enrich` is external to this component.

## How it works
### Enriching the Payload
1. The `enrich` method is called with a `payload`, `agent`, `task`, and optional `tool_results`.
2. It first checks if `task` is non-empty and if `self.active` is true.
3. It calls `touched_files(tool_results)` to get a list of relevant file paths.
4. It determines a cache key based on `agent`, `task`, `files`, and any stale file information.
5. It checks `self._cache` using the lock. If no block exists, it proceeds to build the blocks.
6. It calls `_knowledge_blocks` to generate `relevant_components` and `related_to_touched_files`, respecting `max_chars`.
7. It calls `_memory_block` to generate `long_term_memory` from the LTM.
8. The resulting blocks are merged into the input `payload` using `payload.update(blocks)`.
9. The cache is updated, and the modified payload is returned.

### Building Knowledge Blocks
1. `_knowledge_blocks` checks if the knowledge store (`kb`) is available and configured.
2. It iterates through `kb.search` results, formatting lines with path, summary, symbols, and sections, while decrementing the `budget` based on `max_chars`.
3. It then iterates through `files` and calls `kb.neighbors` to find related components, formatting these into `related_to_touched_files` while respecting the remaining `budget`.

### Generating Memory Blocks
1. `_memory_block` checks if LTM is available and configured.
2. It calls `self.ltm.search` with `skip_stale=True` to find memories, potentially doubling the `top_k` for initial retrieval.
3. Hits are sorted first by whether their type is in `PRIORITY_MEMORY_TYPES`, then by score.
4. The top `self.ltm_top_k` hits are formatted, including a date stamp if available via `memory_date` from `ai.modules.vector_memory.vector_memory`.

## Changing it
### Adjusting Knowledge Block Budget
1. Modify `self.max_chars` in `ContextEnricher.__init__` to change the overall character limit.
2. In `_knowledge_blocks`, review the line length checks to see how the budget is consumed by summaries vs. neighbor descriptions.
3. If the budget logic needs refinement, ensure the fallback logic in `_short` is acceptable.

### Changing Memory Priority Logic
1. Modify `PRIORITY_MEMORY_TYPES` constant to include or exclude memory types that should be prioritized in the payload.
2. In `_memory_block`, adjust the sorting key logic if a different prioritization scheme is required.

## Contracts & pitfalls
- The cache key relies on `tuple(allowed_sources) if allowed_sources is not None else None`; passing `None` for `allowed_sources` results in a specific cache key that must be respected.
- The `enrich` method guarantees it never raises an exception; failures in knowledge or memory lookup are caught and logged via `func.debug`.
- The `touched_files` function relies on tool results having a status of "SUCCESS" or "OK" to count a file as touched.
- The knowledge block generation stops immediately (`break`) when the character budget (`budget`) is exceeded for either components or related files.

## Configuration
No configuration.
