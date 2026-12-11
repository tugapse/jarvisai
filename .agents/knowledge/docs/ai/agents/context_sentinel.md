# ContextSentinel (`src/ai/agents/context_sentinel.py`)

This file manages context pressure within an agent by monitoring payload size, distilling large tool outputs into technical facts, and pruning conversation history to maintain operational efficiency.

## Look here to
- determine if the agent's context is exceeding the configured `threshold`
- find out how to force context compression regardless of current pressure (`force=True`)
- see how heavy tool results are archived to Long-Term Memory (LTM) via `vector_memory`
- understand the logic for which historical messages are preserved during pruning
- check the constraints on the context window and output reserve via `current_limits`

## Not here
- The definition of the LLM connector interface (`connector: Any`)
- The specific implementation of memory management (`memory_manager: Any`)
- The definition of heavy result size (`HEAVY_RESULT_CHARS` in [ai/agents/payload_limits.md](/ai/agents/payload_limits.md))

## How it works
### Enforcing Context Limits
1. `enforce_limits` is called, which first checks if compression is necessary via `_over_threshold`.
2. If `force` is true or `_over_threshold` returns true, `_compress` is called.
3. `_compress` retrieves agent memory via `memory_manager.get_agent_memory`.
4. It iterates through `agent_memory.messages_received`, identifying system messages containing "result" that are not in the protected recent set.
5. If a result exceeds `HEAVY_RESULT_CHARS`, `_summarize_data` is called to create a distilled fact sheet.
6. If `vector_memory` is provided, the distilled fact is archived using `vector_memory.add_memory`.
7. The original message in `agent_memory.messages_received` is updated to contain the `summary` instead of the raw result.
8. Conversation history (`agent_memory.history`) is pruned based on keeping recent results and the first/last user messages.
9. The payload is rebuilt with the modified `messages_received` and `conversation_history`.

### Measuring Context Pressure
1. `_over_threshold` calculates an estimated token count based on the JSON serialization of the payload and `overhead_chars`.
2. It retrieves the current context window and reserve using `current_limits`.
3. Pressure is calculated as `est_tokens / delta` (where delta is window minus reserve).
4. If pressure is below `self.threshold`, no action is taken.
5. If pressure is high, a warning is logged via `func.out` and `True` is returned, triggering compression.

### Distilling Data
1. `_summarize_data` constructs a prompt instructing the LLM to act as a "Fact-Sheet Architect."
2. It calls `self.connector.send_raw_request` with the raw result and a specific system prompt to generate a plain text summary.

## Changing it
### Adjusting Context Pressure Threshold
1. Modify `self.threshold` in the `ContextSentinel.__init__` method to change the percentage required to trigger compression.
2. If the heuristic token estimation is inaccurate, adjust the divisor (3.2) in `_over_threshold`.

### Changing Result Archiving Behavior
1. Modify the logic within `_compress` to change which messages are considered "protected" (i.e., which recent results are exempt from distillation).
2. If the archiving mechanism needs to change, update the `memory_type` or `source` string passed to `vector_memory.add_memory`.

## Contracts & pitfalls
- The token estimation heuristic relies on a fixed ratio of ~3.2 characters per token; deviations in serialization complexity will affect pressure readings.
- The `_compress` method assumes that `memory_manager.get_agent_memory(agent_name)` returns an object with accessible `messages_received` and `history` attributes.
- The logic for determining which history items to keep is complex, relying on indices derived from `keep_recent_results` and user message positions; altering this risks losing critical session context.
- The `_summarize_data` method relies on the `connector` successfully executing `send_raw_request` with the specific system prompt "Fact-Sheet Architect."

## Configuration
No configuration.
