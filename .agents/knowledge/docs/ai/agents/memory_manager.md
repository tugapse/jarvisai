# MemoryManager (`src/ai/agents/memory_manager.py`)

This file centralizes the state management for the entire AI system, handling the persistent memory for individual agents and the global context of the orchestration pipeline.

## Look here to
- How to serialize and deserialize the entire system state for saving/loading.
- Where to record the outcome of a tool execution to update the global plan progress.
- How to check if an agent is stuck in a repetitive loop based on tool calls.
- How to inject a message into a specific agent's incoming queue.
- What data structure defines an agent's running notes and history.

## Not here
- The definition of the OrchestratorContext fields: see `OrchestratorContext` dataclass.
- The specific logic for tool execution: see the tool calling mechanism (not in this file).
- The initial configuration of agent names: passed during `MemoryManager` initialization.

## How it works
### Initializing the Manager
1. `MemoryManager.__init__` is called with a list of `agent_names`.
2. It initializes a global `OrchestratorContext` instance.
3. It initializes a dictionary of `AgentMemory` objects, one for each provided `agent_names`.

### Recording a Tool Result
1. `MemoryManager.record_tool_result` is called with agent, tool name, parameters, and result.
2. The result is appended to `self.context.tool_results`.
3. If the result status is "SUCCESS", `self.context.current_step_index` is incremented.
4. `self.add_message_to_agent` is called to queue the result for the executing agent.

### Updating Agent State
1. `MemoryManager.update_agent_history_and_notes` is called with an agent name and a response dictionary.
2. The agent's `notes` and `manifest` are updated from the response.
3. All messages currently in `memory.messages_received` are moved to `memory.history`.
4. A new entry containing the agent's thought and response is appended to `memory.history`.
5. `memory.messages_received` is cleared.

### Checking for Stagnation
1. `MemoryManager.check_stagnation` is called with tool name and parameters.
2. The parameters are normalized using `_normalize_params` (ignoring 'intent' and standardizing lists/strings).
3. A fingerprint (`current_fp`) is created and appended to `self.context.action_history_fp`.
4. The history list is truncated to a maximum length of 5.
5. The count of `current_fp` in the history is checked; if $\ge 3$, `self.context.repeat_count` is set and `True` is returned.

## Changing it
### Modifying Agent State Persistence
1. Update the `AgentMemory` dataclass to include the new state attribute.
2. Update `MemoryManager.serialize` to include the new attribute in the agent dictionary serialization.
3. Update `MemoryManager.load_state` to check for the new attribute and use `setattr` to load it into the corresponding `AgentMemory` instance.

### Changing Loop Detection Threshold
1. Modify the `if len(self.context.action_history_fp) > 5:` line in `MemoryManager.check_stagnation` to change the history window size.
2. Modify the `if occurrences >= 3:` line in `MemoryManager.check_stagnation` to change the required repetition count.

## Contracts & pitfalls
- `load_state` relies on the structure of the input `data` matching the expected keys (`context`, `agents`). If the agent pool changes, the loading logic attempts to map keys but may fail to restore state for unknown agents.
- `record_tool_result` assumes that a "SUCCESS" status in the result dictionary is the sole trigger for advancing `current_step_index`.
- `_normalize_params` explicitly ignores the "intent" key during comparison for loop detection.
- `update_agent_history_and_notes` assumes that `response` will contain the necessary keys (`notes`, `manifest`, `thought`, `response_to_user`) or defaults will be used.

## Configuration
No configuration.
