## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ContextSentinel** | [agents/context_sentinel.py](/agents/context_sentinel.py) |

This component is responsible for monitoring the context pressure within an AI agent's operational state. Its primary responsibility is to prevent context overflow by dynamically assessing the size of the current payload against defined hardware and safety limits. When pressure exceeds a set threshold, it triggers a distillation process to compress verbose tool outputs into concise, technical facts.

The `ContextSentinel` acts as a critical service layer within the agent execution pipeline. It interfaces with the [ai.functions](/ai/functions.md) and relies on a provided `memory_manager` to interact with the agent's state. By archiving distilled facts to [Vector Memory](/ai/vector_memory.md) and pruning the conversation history, it ensures the agent maintains operational context efficiency without exceeding resource constraints.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ContextSentinel.__init__` | Method | Initializes the sentinel with an LLM connector, context threshold, token limits, and a safety buffer. |
| `ContextSentinel.current_limits` | Method | Reads the current context window and output reserve limits from the connected LLM connector. |
| `ContextSentinel.enforce_limits` | Method | Calculates context pressure from a payload and performs memory surgery (distillation and pruning) if the pressure exceeds the threshold. |
| `ContextSentinel._summarize_data` | Method | Converts a raw, verbose tool output into a dense, technical fact sheet by sending a structured request to the LLM connector. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The core logic involves calculating estimated tokens based on the serialized payload size and overhead. If the calculated pressure exceeds `self.threshold`, the system iterates through past system messages. Heavy results are passed to `_summarize_data` to generate a dense summary. This summary is then archived in the `vector_memory`, and the original message in the agent's memory is replaced with a summary object. Finally, the conversation history is pruned to retain only the most recent, necessary entries.
- **Side Effects:** Interacts with the network via `self.connector.send_raw_request` during data distillation. It mutates the state of the `memory_manager` (by updating `messages_received` and `history`) and interacts with the `vector_memory` store.
- **Error Handling:** Catches exceptions when calling `self.connector.get_context_limit()` and `self.connector.get_max_tokens()` within `current_limits`, falling back to default values. It also includes a warning mechanism (`self._warned_unmeasurable`) if context limits cannot be reliably measured.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.color](/ai/color.md)