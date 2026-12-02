## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MemoryManager | /ai/agents/memory_manager.py |

This component is responsible for centralizing and managing the persistent state across all agents and the global orchestration pipeline. It provides mechanisms to store, retrieve, serialize, and load the memory of individual agents, ensuring that the system retains context across execution cycles. It also manages the global context, tracking tool execution results and the overall plan progression.

The `MemoryManager` acts as the core state service within the application architecture. It utilizes `AgentMemory` to track per-agent state and `OrchestratorContext` to track system-wide progress. It interacts with other components by providing state hooks, such as recording tool results which influences the global context tracked in [ai/agents/memory_manager.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentMemory` | Class | Stores the internal state and history of a single agent. |
| `OrchestratorContext` | Class | Stores the global context for the orchestration pipeline. |
| `MemoryManager.__init__` | Method | Initializes the MemoryManager, setting up context and agent memory structures based on provided agent names. |
| `MemoryManager.serialize` | Method | Collapses the live memory state into a serializable dictionary containing context and all agent memories. |
| `MemoryManager.load_state` | Method | Restores the memory state from a provided serialized dictionary, safely mapping keys. |
| `MemoryManager.get_agent_memory` | Method | Retrieves the `AgentMemory` object associated with a specific agent name. |
| `MemoryManager.add_message_to_agent` | Method | Adds a message payload to a target agent's received messages queue, creating the memory on-demand if necessary. |
| `MemoryManager.record_tool_result` | Method | Records the result of a tool execution into the global context and notifies the executing agent. |
| `MemoryManager.update_agent_history_and_notes` | Method | Updates an agent's internal memory by moving received messages to history and injecting new thoughts/notes. |
| `MemoryManager.check_stagnation` | Method | Tracks identical tool calls to detect architectural loops by normalizing parameters and checking history. |
| `MemoryManager.clear` | Method | Resets the state of a specific agent and clears the outcome context for that agent. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system maintains state through two primary dataclasses: `AgentMemory` (per-agent state) and `OrchestratorContext` (global state). State persistence is handled by `serialize` (converting objects to dictionaries) and `load_state` (rehydrating objects from dictionaries). Loop detection relies on `_normalize_params` to create a canonical fingerprint for tool calls, which is then tracked in `context.action_history_fp` within `check_stagnation`.
- **Side Effects:** The code interacts with external state by serializing/deserializing memory structures, which implies potential I/O if used with external storage (though the methods themselves only manipulate in-memory dictionaries). It mutates the internal state of `self.context` and `self.agents` dictionaries.
- **Error Handling:** `load_state` handles missing keys gracefully using `.get()` and checks for the existence of attributes before setting values. `get_agent_memory` returns `None` if the requested agent name is not found.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `dataclasses`, `typing`
- **Internal:** [ai/agents/memory_manager.py](/ai/agents/memory_manager.py)
