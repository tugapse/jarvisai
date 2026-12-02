## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ContextSentinel | /src/ai/agents/context_sentinel.py |

This component is responsible for monitoring the context window pressure of an AI agent during operation. Its primary responsibility is to prevent context overflow by intelligently compressing verbose tool outputs into distilled technical facts. When context pressure exceeds a predefined threshold, it archives these facts into Long-Term Memory (LTM) and prunes the agent's conversation history to maintain operational efficiency.

The `ContextSentinel` acts as a critical service layer within the application architecture, sitting between the agent's execution loop and the memory management system. It interfaces with the LLM connector to measure limits and utilizes the [ai/functions.md] for logging and the [ai/color.md] for output formatting, ensuring the agent remains within hardware constraints while preserving critical knowledge via the [ai/agents/context_sentinel.md] logic.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ContextSentinel` | Class | Monitors context pressure and performs distilled compression of tool outputs. |
| `current_limits()` | Method | Reads the current context window and output reserve limits from the connected LLM connector. |
| `enforce_limits()` | Method | Calculates context pressure, triggers distillation and pruning if the threshold is exceeded, and returns the modified payload and a status flag. |
| `_summarize_data()` | Method | Converts complex tool output into a dense, technical fact sheet by issuing a specialized request to the LLM connector. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component calculates context pressure by estimating token usage based on the serialized payload size and the available context window delta. If pressure is high, it iterates through past system messages, identifies heavy outputs, and calls `_summarize_data` to create a dense summary. This summary is then archived in the provided `vector_memory`, and the original message in the agent's memory is replaced with a summary object containing the distilled facts. Finally, the agent's history is pruned based on a configurable retention policy.
- **Side Effects:** Interacts with the network via `self.connector` to call `get_context_limit()`, `get_max_tokens()`, and `send_raw_request()`. It also mutates the state of the `agent_memory` object passed into `enforce_limits`.
- **Error Handling:** It includes `try...except` blocks within `current_limits()` to gracefully handle exceptions when querying context limits from the connector, defaulting to configured values if the connector fails.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `typing`
- **Internal:** [ai/functions.md], [ai/color.md]
