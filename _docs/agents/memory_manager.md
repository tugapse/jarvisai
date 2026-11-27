## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **MemoryManager** | [ai/agents/memory_manager.py](/ai/agents/memory_manager.py) |

This component is responsible for centralizing and managing the persistent state across all agents and the global orchestration pipeline. It encapsulates the memory structures for individual agents, such as their running notes and interaction history, alongside a global context tracking the overall task execution flow. Its primary responsibility is to provide mechanisms for saving, loading, and querying this complex, multi-faceted state.

The `MemoryManager` acts as a core service layer within the application architecture. It aggregates the state models, `AgentMemory` and `OrchestratorContext`, allowing the system to maintain continuity between execution cycles. It interfaces with the overall system flow by recording tool results and tracking agent progress, which is crucial for the stability and coherence of the [OrchestratorContext](/ai/agents/memory_manager.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentMemory` | Class | Stores the internal state and history of a single agent. |
| `OrchestratorContext` | Class | Stores the global context for the orchestration pipeline. |
| `MemoryManager.__init__` | Method | Initializes the MemoryManager, setting up tracking for specified agents. |
| `MemoryManager.serialize` | Method | Collapses the live memory state into a serializable dictionary. |
| `MemoryManager.load_state` | Method | Restores the memory state from a provided serialized dictionary. |
| `MemoryManager.get_agent_memory` | Method | Retrieves the memory object for a specific agent by name. |
| `MemoryManager.add_message_to_agent` | Method | Adds a message payload to a target agent's received messages queue, creating the agent if necessary. |
| `MemoryManager.record_tool_result` | Method | Records the result of a tool execution in both the global context and the executing agent's memory. |
| `MemoryManager.update_agent_history_and_notes` | Method | Updates an agent's internal memory by moving received messages to history and injecting new thoughts/notes. |
| `MemoryManager.check_stagnation` | Method | Tracks identical tool calls to detect architectural loops based on normalized parameters. |
| `MemoryManager.clear` | Method | Resets the state of a specific agent and clears the outcome context. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system relies on dataclasses to model state immutably where possible, using `asdict` for serialization. State persistence is managed by `serialize` and `load_state`, which perform deep dictionary mapping. Loop detection (`check_stagnation`) uses a custom normalization function (`_normalize_params`) to ensure that semantically identical tool calls, regardless of minor formatting differences, are recognized as repetitions.
- **Side Effects:** Mutates internal state (`self.context` and `self.agents`) upon calling `record_tool_result`, `add_message_to_agent`, `update_agent_history_and_notes`, and `clear`. The `serialize` method produces an external data structure.
- **Error Handling:** `load_state` includes checks (`if not data: return`) to handle empty input. `get_agent_memory` gracefully returns `None` if the requested agent name is not tracked.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `dataclasses`, `typing`
- **Internal:** None