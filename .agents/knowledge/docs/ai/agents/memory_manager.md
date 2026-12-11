# MemoryManager (`src/ai/agents/memory_manager.py`)

This file centralizes the state management for the entire AI system, tracking the internal state of individual agents and the global orchestration context.

## Look here to
- How to persist or restore the entire system state using `serialize` and `load_state`?
- Where to add a new message to an agent's queue, potentially creating the agent on the fly?
- How to record a tool execution result, which updates both global context and agent memory?
- How to detect if the system is entering an infinite loop based on tool call patterns?
- What data structure holds the agent's running notes and interaction history?

## Not here
- The definition of the primary task or the overall execution plan is held in `OrchestratorContext` within this file.
- The specific logic for tool execution itself is external to this memory management layer.

## How it works
### Initializing State
1. The `MemoryManager` is initialized with a list of `agent_names`.
2. It creates an `OrchestratorContext` instance for global tracking.
3. It initializes a dictionary of `AgentMemory` objects, one for each provided agent name.

### Recording a Tool Result
1. `record_tool_result` is called with agent, tool name, parameters, and result.
2. The result is appended to `self.context.tool_results`.
3. If the result status is "SUCCESS", `self.context.current_step_index` is incremented.
4. `add_message_to_agent` is called to queue the result as a system message for the executing agent.

### Updating Agent Memory
1. `update_agent_history_and_notes` is called with the agent name and a response dictionary.
2. The agent's `notes` and `manifest` are updated from the response.
3. All messages currently in `memory.messages_received` are moved into `memory.history`.
4. A final entry containing the agent's thought and response is appended to `memory.history`.
5. `memory.messages_received` is cleared.

### Checking for Stagnation
1. `check_stagnation` calculates a normalized fingerprint (`current_fp`) of the tool call parameters, ignoring the "intent" key.
2. This fingerprint is added to `self.context.action_history_fp`, maintaining a history window of 5 entries.
3. The count of `current_fp` in the history is checked; if it reaches 3 or more, the function returns `True` and sets `self.context.repeat_count`.

## Changing it
### Modifying Agent Initialization
1. Update the `agent_names` list passed to the `MemoryManager` constructor.
2. Ensure any new agent names are correctly registered in the calling pipeline logic.

### Changing Loop Detection Threshold
1. Modify the threshold check in `check_stagnation` (currently `occurrences >= 3`).
2. If the history window size needs adjustment, modify the check `if len(self.context.action_history_fp) > 5:`.

## Contracts & pitfalls
- `load_state` relies on the structure of the input dictionary matching the expected keys (`context`, `agents`) and the existence of attributes on the target objects.
- `record_tool_result` assumes that a "SUCCESS" status in the result dictionary should advance the orchestration step index.
- `_normalize_params` explicitly ignores the "intent" key during loop detection; changes to this key's meaning will require updating this normalization logic.
- `update_agent_history_and_notes` relies on the response dictionary containing `notes`, `manifest`, and optionally `thought` or `response_to_user`.

## Configuration
No configuration.
