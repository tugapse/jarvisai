# MemoryTools (`src/ai/modules/vector_memory/memory_tools.py`)

This file provides a service-oriented toolset (`MemoryTools`) for managing an agent's long-term memory, connecting the agent to a persistent ChromaDB vector store via methods like `query_memory` and `remember`.

## Look here to
- How do I recall facts from long-term memory using `query_memory`?
- What parameters are required to save a new fact using `remember`?
- Where is the logic for marking older memories as outdated when a new fact is saved?
- How do I trigger a summary of recent learning into long-term memory?
- What is the structure of the output when `query_memory` returns results?

## Not here
- The underlying implementation details of the vector store interaction: handled by [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The definition of the base tool interface: defined in [ai/tools/base.md](/ai/tools/base.md).
- The structure of the tool registry itself: managed by [ai/tools/category.md](/ai/tools/category.md).

## How it works
### Querying Memory
1. Call `query_memory` with a `query` (or `search`) string.
2. Check if `self.vector_memory` is initialized; if not, return FAILED.
3. If `query` is missing, return FAILED.
4. Retrieve `top_k` and `kind` from kwargs, defaulting to 3 and None respectively.
5. Call `self.vector_memory.search(query, top_k=top_k, types=[kind] if kind else None)`.
6. If no memories are returned, return SUCCESS with an empty results list.
7. If memories exist, map each memory `m` to the string format `[memory_label(m)] m['content']`, and return SUCCESS with the list, along with `MEMORY_DATES_NOTE`.
8. If an exception occurs, log the error via `func.error` and return FAILED.

### Remembering a Fact
1. Call `remember` providing a `fact` (or `content`/`text`).
2. Check if `self.vector_memory` is initialized; if not, return FAILED.
3. Validate that `fact` is present.
4. Determine `kind` from kwargs, defaulting to "fact", and ensure it is in `REMEMBER_KINDS`.
5. Process `replaces` using `as_refs` to get a list of IDs.
6. If `self.vector_memory` has a `remember` method, call it and process the result via `remember_report`.
7. Otherwise, call `self.vector_memory.add_memory(str(fact), source="AGENT", memory_type=kind)` and return the resulting ID.
8. If an exception occurs, log the error via `func.error` and return FAILED.

### Triggering Reflection
1. Call `trigger_reflection`.
2. Check if `self.vector_memory` is initialized; if not, return FAILED.
3. Call `self.vector_memory.trigger_reflection()` to get the count of archived insights.
4. Return SUCCESS with a message summarizing the count.
5. If an exception occurs, log the error via `func.error` and return FAILED.

## Changing it
### Changing the Memory Label Format
1. Modify the `memory_label` function in this file.
2. Ensure that any changes to the expected structure of `hit` (e.g., new keys) are documented in the function's docstring.
3. Verify that the logic correctly handles the absence of `created_at` or `id`.

### Modifying Memory Types
1. Update the `REMEMBER_KINDS` tuple at the top of the file to include new memory types.
2. Update the validation logic within `remember` to accept the new kind.
3. Update the `query_memory` function to allow the new kind to be passed via `kind` or `type` kwargs.

## Contracts & pitfalls
- When two memories disagree, the newer one is considered current; this is enforced by the logic in `memory_label`.
- When using `remember` with `replaces`, the provided IDs must correspond to existing memories that the system can identify as outdated.
- If `self.vector_memory` is not initialized, all memory tools will immediately return a FAILED status.
- The `MEMORY_DATES_NOTE` dictates that if a user corrects a fact, `remember` must be called with the `replaces` argument containing the original memory's ID.

## Configuration
No configuration.
