# AgentOrchestrator (`src/ai/agents/agent_orchestrator.py`)

This file manages the entire multi-agent execution lifecycle, handling routing between agents, state persistence across turns, context management, and tool authorization.

## Look here to
- How to start or resume an agent pipeline run using `run_loop`?
- Where to modify the maximum number of execution steps (`MAX_ITERATIONS`)?
- How to implement custom logic for agent state persistence between turns?
- How to change the default agent routing logic when an agent produces a response?
- Where to configure which tools require explicit human approval (`HIL_TOOLS`)?
- How to ensure context size limits are respected during LLM requests?

## Not here
- The specific implementation details of an individual agent's logic or prompt structure ([ai/agents/agent_io.md]).
- The definition of available tools or their signatures ([ai/tools/tool_registry.md]).
- The logic for how context is compressed or summarized ([ai/agents/context_sentinel.md]).
- The mechanism for saving and loading session state ([ai/agents/session_manager.md]).

## How it works
### Starting a new pipeline run
1. `run_loop` is called with `user_prompt` and `session_id`.
2. `_get_saved_session` determines if a session exists; if not, state is reset, and the `user_prompt` is added to the initial agent's memory.
3. The loop iterates from `start_iteration` up to `start_iteration + max_iterations`.
4. Inside the loop, the current agent's memory is retrieved, and context is updated.
5. `_assemble_agent_tools` gathers the agent's allowed tools, and `_prepare_payload` builds the LLM input, enforcing context limits via `context_sentinel.enforce_limits`.
6. `llm_connector.send_request` is called to get the response.
7. `_process_agent_response` interprets the response: it checks for status, processes thoughts, and determines the `next_agent`.
8. State is committed via `session_manager.commit` using `_capture_state`.
9. If the response requires user input (`_awaiting_user` is set), the loop returns `awaiting_user`. If the agent signals completion (`DONE_SIGNAL`), the loop continues to the next defined entry point.
10. If the loop completes all iterations, it returns `max_iterations`.

### Compacting a session
1. `compact_session` is called with a `session_id`.
2. The session state is loaded via `session_manager.get_session()`.
3. For each agent, `context_sentinel.enforce_limits` is called with `force=True` to summarize and prune history based on context pressure.
4. If vector memory is available, `vector_memory.trigger_reflection()` runs, and `_consolidate_memory` resolves memories.
5. The updated state is committed using `session_manager.commit`.

## Changing it
### Modifying the iteration limit
1. Change the `MAX_ITERATIONS` constant at the top of the file.
2. If you need a per-pipeline limit, modify the logic within `run_loop` to use a custom value from `pipeline_config` instead of relying solely on the constant.

### Changing how context is limited
1. Modify the `KEEP_RECENT_RESULTS` constant or the logic within `_capped_history` to alter how many recent tool results are kept in full vs. summarized.
2. Adjust the `context_sentinel` initialization parameters in `__init__` to change the token thresholds used for compression.

### Altering tool authorization logic
1. Modify `_gatekeeper` to change the conditions under which a tool requires user approval (e.g., changing the check against `ALWAYS_GATED_TOOLS`).
2. To change the default list of tools requiring HIL, modify the `GATED_TOOLS` list or the logic in `get_hil_tools` which reads `ProgramSetting.HIL_TOOLS` from `ai/config.md`.

## Contracts & pitfalls
- The `_process_agent_response` function is the single source of truth for routing; any change here affects the entire flow.
- State persistence relies heavily on `_capture_state` correctly serializing all necessary components (memory, context plan, etc.).
- If `_handle_tool_execution` returns `False` due to authorization, the flow must correctly transition to `_hand_to_user` or remain on the current agent based on the specific failure mode (e.g., `NEEDS_APPROVAL` vs `DENIED`).
- The `_capped_messages` function's logic for calculating the token limit based on `context_sentinel.current_limits()` is fragile and relies on the sentinel correctly reporting available window/reserve.
- If `_initialize_modules` fails to initialize `self.knowledge`, subsequent calls to `_mark_knowledge_stale` or `_auto_update_knowledge` will fail silently or require explicit error handling.

## Configuration
- `MAX_ITERATIONS`: Controls the maximum number of turns before the loop terminates with "max_iterations". Default is 300.
- `MANAGER_AGENT_ROLE`: Defines the role string used for the management agent.
- `STOP_SIGNAL`, `DONE_SIGNAL`, `USER_TARGET`, `SELF_TARGET`: Constants used throughout the routing logic to define termination and targeting states.
- `full_access`: A boolean flag set during initialization that bypasses certain authorization checks for tools.
- `HIL_TOOLS` (via `ProgramSetting.HIL_TOOLS`): Controls the list of tools requiring human approval, read by `get_hil_tools`.
- `AGENT_TOOL_CATEGORIES` (via `ProgramSetting.AGENT_TOOL_CATEGORIES`): Determines if tools are presented as categories or individually.
- `KNOWLEDGE_INJECT_TOP_K` (via `ProgramSetting.KNOWLEDGE_INJECT_TOP_K`): Sets the maximum number of knowledge documents injected into the prompt. Default is 4.
- `KNOWLEDGE_INJECT_MAX_CHARS` (via `ProgramSetting.KNOWLEDGE_INJECT_MAX_CHARS`): Sets the maximum character limit for injected knowledge. Default is 1500.
- `LTM_INJECT_TOP_K` (via `ProgramSetting.LTM_INJECT_TOP_K`): Sets the maximum number of long-term memory items injected into the prompt. Default is 4.
- `LTM_MIN_RELEVANCE` (via `ProgramSetting.LTM_MIN_RELEVANCE`): The minimum relevance score required for LTM items to be injected. Default is 0.3.
- `LTM_AUTO_REFLECT_MIN` (via `ProgramSetting.LTM_AUTO_REFLECT_MIN`): The threshold of new memories required before an automatic reflection/consolidation is triggered upon completion. Default is 15.
- `KNOWLEDGE_AUTO_UPDATE` (via `ProgramSetting.KNOWLEDGE_AUTO_UPDATE`): Boolean flag to enable automatic regeneration of knowledge for changed files. Default is True.
- `KNOWLEDGE_AUTO_UPDATE_MAX` (via `ProgramSetting.KNOWLEDGE_AUTO_UPDATE_MAX`): Limits the number of files to regenerate knowledge for during auto-update. Default is 5.
