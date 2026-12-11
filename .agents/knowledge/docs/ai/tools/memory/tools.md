# MemoryTools (`src/ai/tools/memory/tools.py`)

This file provides a service-oriented toolset for managing an agent's long-term memory, connecting the agent to a persistent ChromaDB vector store.

## Look here to
- How do I recall facts from long-term memory using `query_memory`?
- Where do I save a new fact or decision using the `remember` tool?
- How do I trigger a summary of recent learning into memory using `trigger_reflection`?
- What are the specific memory kinds available for storage (`decision`, `user_preference`, `fact`)?
- How should I handle updating or superseding existing memories when calling `remember`?

## Not here
- The underlying implementation details of the vector store search or addition are in [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The definition of a tool interface is in [ai/tools/base.md](/ai/tools/base.md).
- The tool category structure is defined in [ai/tools/category.md](/ai/tools/category.md).

## How it works
### Querying Memory
1. The agent calls `query_memory` with a `query` string and optional `top_k` and `kind`.
2. It checks if `self.vector_memory` is initialized; if not, it returns a FAILED status.
3. It calls `self.vector_memory.search(query, top_k=top_k, types=[kind] if kind else None)`.
4. If memories are found, it formats them using `memory_label` and returns a SUCCESS status with the results.
5. If no memories are found, it returns a SUCCESS status with an empty results list and a note.
6. If an exception occurs, it logs the error and returns a FAILED status.

### Storing a Fact
1. The agent calls `remember` providing a `fact` (or `content`/`text`), an optional `kind`, and optional `replaces` IDs.
2. It checks if `self.vector_memory` is initialized; if not, it returns a FAILED status.
3. It processes `replaces` using `as_refs` to get a list of IDs.
4. It calls `self.vector_memory.remember(...)` if the method exists, then formats the result using `remember_report`.
5. Otherwise, it calls `self.vector_memory.add_memory(...)` and returns the new ID.
6. If an exception occurs, it logs the error and returns a FAILED status.

### Triggering Reflection
1. The agent calls `trigger_reflection`.
2. It checks if `self.vector_memory` is initialized; if not, it returns a FAILED status.
3. It calls `self.vector_memory.trigger_reflection()`.
4. It returns a SUCCESS status indicating the count of archived insights.
5. If an exception occurs, it logs the error and returns a FAILED status.

## Changing it
### Modifying Memory Search Parameters
1. Update the default values or logic within `query_memory` for `top_k` or `kind` handling.
2. Ensure any changes to the expected input structure are documented in the tool's description.

### Changing Memory Kind Validation
1. Modify the `REMEMBER_KINDS` tuple in `src/ai/tools/memory/tools.py`.
2. If adding a new kind, ensure the logic in `remember` correctly handles the new string value.

## Contracts & pitfalls
- When two memories disagree, the newer one (based on `created_at`) is considered current.
- When calling `remember` with `replaces`, the older memories listed are marked out of date.
- The `query_memory` tool returns results formatted as `[kind · date written · m-id] text`.
- If `self.vector_memory` is not initialized, all memory operations will fail with a specific error message.
- The `remember` tool requires a non-empty `fact` string.

## Configuration
No configuration.
