# VectorMemory (`src/ai/modules/vector_memory/vector_memory.py`)

This file manages the entire lifecycle of long-term memory, handling embedding, storage in a vector database, retrieval, and knowledge synthesis (reflection).

## Look here to
- How do I change the weighting applied to recency, importance, or relevance during memory search?
- Where do I configure the path for the persistent ChromaDB storage?
- How can I force the system to use a specific LLM for memory rating instead of the default settings?
- What is the flow for consolidating groups of similar memories using the LLM?
- How do I implement a custom embedding provider (e.g., for a different model)?
- Where is the logic to determine if a memory has expired based on its kind?

## Not here
- The specific implementation details of the underlying LLM calls are in [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The logic for resolving paths like "@ROOT" is in [ai/tools/base.md](/ai/tools/base.md).
- The definition of memory kinds and default importance scores are constants within this file.

## How it works
### Adding a new memory
1. Call `add_memory` with content, source, and type.
2. Determine importance using `_importance`, which checks for `llm_importance` flag.
3. If no vector is provided, `self.embedder.embed(content)` is called to generate the vector.
4. A unique `memory_id` is generated via SHA256.
5. A record dictionary is built, including status, timestamps, and file fingerprints if `files` are provided.
6. `self.db.upsert` stores the ID, vector, and metadata in ChromaDB.
7. `self.new_memories` counter is incremented.

### Remembering/Updating a memory
1. Call `remember` with content and potential `replaces` IDs.
2. Check if the exact content already exists; if so, `_touch` is called, and no new memory is stored.
3. Search for similar active candidates using `_similar_active` based on the new content's vector.
4. Relations are determined via `_relations` (LLM or similarity threshold).
5. If a 'same' match is found and no explicit replacements exist, the existing memory is touched.
6. If updates are found, the new memory is added via `add_memory`.
7. The `supersede` method is called to mark old/updated memories as `STATUS_SUPERSEDED`.

### Searching for relevant memories
1. The query string is embedded using `self.embedder.embed(query)` to get `query_vector`.
2. `self.db.query` retrieves candidates from ChromaDB, potentially filtered by `types`.
3. Each result is processed: relevance is checked against `min_relevance`.
4. Status checks are performed: `include_superseded` and `skip_stale` logic applies.
5. Recency and Importance scores are calculated using `_calculate_recency_score` and the stored importance.
6. A final `final_score` is computed as a weighted sum of recency, importance, and relevance, penalized by `STALE_PENALTY` if files changed.
7. Results are sorted by `final_score` and returned, with `last_accessed_at` updated if `touch` is true.

### Knowledge Synthesis (Reflection)
1. `trigger_reflection` retrieves recent memories using `retrieve_memories` (defaulting to `lookback_k`).
2. If enough memories are retrieved, `self.llm.summarize_and_reflect` synthesizes insights.
3. Each insight is stored using `remember` with `kind="reflection"` and `may_supersede=False`.

## Changing it
### Adjusting Memory Retrieval Weights
1. Modify `self.recency_weight`, `self.importance_weight`, or `self.relevance_weight` in the `VectorMemory.__init__` call.
2. If using the default weights, modify the constants in `VectorMemory.__init__`.

### Changing Default Memory Importance
1. Modify the `DEFAULT_IMPORTANCE` dictionary at the top of the file to change the baseline importance for memory kinds like "fact" or "decision".

### Modifying Memory Expiration Logic
1. Adjust the `DEFAULT_EXPIRE_DAYS` dictionary to change the default lifespan (in days) for specific memory types like "chat_turn".
2. If custom expiration is needed, pass a dictionary to `VectorMemory.__init__` for `expire_days`.

### Altering Consolidation Similarity Thresholds
1. Change `CONFLICT_MIN` to adjust the similarity threshold required for grouping memories during consolidation.
2. Change `MAX_GROUP` to limit the maximum number of memories considered in a single consolidation group.

## Contracts & pitfalls
- **Durable Kinds:** Memories of kinds in `DURABLE_KINDS` ("decision", "user_preference", "fact") are only superseded, never deleted, even if they are replaced.
- **Supersedence:** When `remember` is called, if the new content is similar to an existing memory, the existing memory is marked `STATUS_SUPERSEDED` by the new memory's ID.
- **LLM Dependency:** `consolidate` and `remember` rely heavily on the LLM being available and returning parsable output; failure results in skipping the operation or using fallback logic.
- **Staleness:** If a memory's associated files change, it will be flagged as stale, potentially affecting its ranking in `search` if `skip_stale=True`.
- **ID Resolution:** `resolve_ids` relies on prefixes (`m-`) or exact matches; ambiguous references will be treated as unknown.

## Configuration
No configuration.
