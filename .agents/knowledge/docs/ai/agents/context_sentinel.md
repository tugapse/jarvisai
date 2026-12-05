# ContextSentinel (`src/ai/agents/context_sentinel.py`)

This file manages context pressure within an agent by monitoring payload size, distilling large tool outputs into technical facts, and pruning conversation history to maintain operational efficiency.

## Look here to
- How do I force context compression regardless of the current pressure?
- Where is the logic to determine if context pressure is high enough to trigger compression?
- How can I modify the criteria for deciding which tool results are summarized and archived?
- What are the parameters controlling how many recent results are kept whole during compression?
- How is the context pressure calculated based on payload size and available window?

## Not here
- The specific implementation details of the LLM connector used for distillation are abstracted by the `connector` argument.
- The definition of the agent memory structure is managed by the `memory_manager` ([ai/agents/context_sentinel.md] references this concept).
- The specific methods for adding memory to the Vector Memory are handled by the `vector_memory` object.

## How it works
### Enforcing Context Limits
1. The process begins by calling `enforce_limits` with the current `payload`.
2. It checks if `force` is true or if `_over_threshold` returns true.
3. If the threshold is exceeded, `_compress` is called.
4. `_compress` iterates through `agent_memory.messages_received`, identifying system messages containing tool results that are older than the `keep_recent_results` window and exceed 2000 bytes in JSON representation.
5. For heavy results, `_summarize_data` is called via the `connector` to create a distilled fact sheet.
6. If `vector_memory` is provided, the distilled fact is archived using `vector_memory.add_memory`.
7. The original heavy result in `agent_memory.messages_received` is replaced with a summary object.
8. Finally, `_compress` prunes `agent_memory.history` based on `keep_recent_results` and the indices of the results that were protected from summarization.
9. The modified `payload` is returned.

### Measuring Context Pressure
1. `_over_threshold` first calls `current_limits` to get the available context window and reserve from the `connector`.
2. It calculates an estimated token count based on the JSON serialization of the `payload` plus `overhead_chars`, using a heuristic of 3.2 characters per token.
3. Context pressure is calculated as `est_tokens / delta` (where `delta` is the available window minus reserve).
4. If pressure is below `self.threshold`, the function returns False, and no compression occurs.

## Changing it
### Adjusting the Context Pressure Threshold
1. Modify the `self.threshold` value in the `ContextSentinel.__init__` method to change the trigger point for compression.
2. If the heuristic calculation needs adjustment, modify the division factor (3.2) within `_over_threshold`.

### Changing Distillation Content Requirements
1. Modify the `instruction` dictionary within `_summarize_data` to change the persona or required output format for the LLM.
2. Change the size check (`> 2000`) in `_compress` to alter which tool outputs are considered "heavy" enough to be distilled.

### Modifying History Pruning Logic
1. Change the `keep_recent_results` parameter passed to `enforce_limits` to alter how many recent tool results are preserved whole.
2. Adjust the hardcoded history pruning limit (e.g., `len(history) - 3`) within `_compress` to change the general conversation history retention policy.

## Contracts & pitfalls
- The calculation in `_over_threshold` relies on a fixed heuristic of 3.2 characters per token; actual tokenization may differ.
- The `connector.get_context_limit()` and `connector.get_max_tokens()` calls in `current_limits` are wrapped in `try/except` blocks, meaning failure results in using the initialized `max_tokens` and `buffer`.
- The summary note added to the result in `_compress` explicitly warns the agent not to repeat the call, which is a critical contract for downstream agents.
- The distillation process is blocking, as it relies on `self.connector.send_raw_request`.

## Configuration
No configuration.
