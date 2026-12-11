# AgentOrchestrator (`src/ai/agents/agent_orchestrator.py`)

This file manages the entire multi-agent execution lifecycle, handling state persistence, context management, tool authorization, and routing between agents based on LLM responses.

## Look here to
- How to start or resume a multi-agent run using `run_loop` with a specific `session_id`.
- Where to modify the maximum number of execution steps (`MAX_ITERATIONS`).
- How to implement or change the authorization logic for tools using `_gatekeeper`.
- How to configure or inspect the tools available to a specific agent via `_allowed_tools`.
- Where to hook into the process of saving or loading session state using `SessionManager`.
- How to adjust context size limits or knowledge injection parameters via `ContextEnricher` initialization.

## Not here
- The definition of individual agent behaviors or prompts: these are defined in the pipeline configuration passed to `__init__`.
- The specific implementation of LLM calls: handled by `LLMConnector` ([ai/agents/llm_connector.md](/ai/agents/llm_connector.md)).
- The definition of individual tools: these are registered via `ToolRegistry` ([ai/tools/tool_registry.md](/ai/tools/tool_registry.md)).
- The logic for user input handling: managed by `AgentIO` ([ai/agents/agent_io.md](/ai/agents/agent_io.md)).

## How it works
### Starting a new run
1. `run_loop` is called with `user_prompt` and `session_id`.
2. `_get_saved_session` checks `AgentSessionManager` ([ai/agents/session_manager.md](/ai/agents/session_manager.md)); if no state, it resets state and sets the entry point.
3. The loop iterates from `start_iteration` up to `start_iteration + max_iterations`.
4. Inside the loop, `_assemble_agent_tools` gathers available tools for `current_agent`.
5. `_prepare_payload` constructs the LLM input, incorporating context from `ContextSentinel` ([ai/agents/context_sentinel.md](/ai/agents/context_sentinel.md)).
6. `llm_connector.send_request` executes the LLM call.
7. `_process_agent_response` interprets the LLM output to determine `next_agent`.
8. `session_manager.commit` persists the state before the next iteration.
9. The loop continues with `current_agent = next_agent` until a terminal signal (`DONE_SIGNAL`, `USER_TARGET`, `max_iterations`) is reached.

### Handling User Interaction
1. If `_process_agent_response` determines the target is `USER_TARGET`, `_hand_to_user` is called.
2. `_hand_to_user` emits a `QUESTION` event and requests input via `io.request_user_input`.
3. If input is received, it's added to memory; otherwise, `_awaiting_user` is set, causing `run_loop` to return `awaiting_user`.

### Context Compression and Knowledge Update
1. Before LLM request, `context_sentinel.enforce_limits` runs, potentially compressing the payload.
2. If a tool write operation occurs, `_mark_knowledge_stale` flags affected files.
3. Upon loop completion (`_finish`), if knowledge was changed, `_auto_update_knowledge` attempts to regenerate knowledge for changed files.

## Changing it
### Modifying Tool Authorization Rules
1. Update the list `GATED_TOOLS` or `MCP_ADMIN_TOOLS` to change default gated tools.
2. Modify the logic within `_gatekeeper` to change when `full_access` bypasses approval.
3. If implementing a new approval rule, update the logic in `ai/agents/approval_scope.py` ([ai/agents/approval_scope.md](/ai/agents/approval_scope.md)) and ensure the tool is correctly decorated.

### Changing Context Size Limits
1. Adjust `DEFAULT_TOOL_RESULT_MAX_CHARS`, `HEAVY_RESULT_CHARS`, or `HISTORY_RESULT_MAX_CHARS` in `ai/agents/payload_limits.py` ([ai/agents/payload_limits.py](/ai/agents/payload_limits.py)).
2. Modify the initialization parameters passed to `ContextEnricher` in `__init__` to change `KNOWLEDGE_INJECT_TOP_K` or `LTM_INJECT_TOP_K`.

### Altering Session Persistence Behavior
1. Modify the logic inside `compact_session` to change what data is included in the state report.
2. Adjust the logic in `_capture_state` to include or exclude specific memory fields when saving state.

## Contracts & pitfalls
- The `run_loop` relies on `AgentSessionManager` ([ai/agents/session_manager.md](/ai/agents/session_manager.md)) to correctly load and commit state; state corruption will lead to unpredictable behavior.
- Tool execution relies on `_gatekeeper` to correctly determine if user approval is needed; bypassing this can lead to unauthorized actions.
- Context compression (`ContextSentinel`) is aggressive; relying on the full history being present in the payload is unsafe if compression is active.
- The transition logic in `_process_agent_response` is complex; an unexpected return value from the LLM (e.g., missing `action` field) defaults to the current agent, which might cause infinite loops if not handled by `_handle_idle_turn`.
- MCP tools require the `mcp_bridge` to be initialized correctly via `_initialize_mcp` before any MCP tool can be used.

## Configuration
- `max_iterations`: Controls the maximum number of loop iterations, defaults to `MAX_ITERATIONS` (300).
- `scope`: Controls whether the orchestrator uses knowledge/memory across all projects or just the current one.
- `mcp`: Boolean flag determining if MCP servers and admin tools are initialized.
- `oneshot_hil_tools`: A list of tools that require human approval specifically during a one-shot run.
- `HIL_TOOLS`: List of tools requiring human approval, read via `ProgramSetting.HIL_TOOLS` in `ai/config.md`.
- `full_access`: Boolean flag that allows gated tools to run without asking the user, except for `ALWAYS_GATED_TOOLS`.
