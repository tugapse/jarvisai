# Program (`src/ai/program.py`)

This file serves as the main orchestrator for the JARVIS application, coordinating configuration loading, service initialization, LLM interaction, tool execution, and managing the primary chat and agentic loops.

## Look here to
- How do I initialize the core services like `ModelOrchestrator` and `HistoryManager` from CLI arguments?
- Where is the logic to load user-defined tools from the file system and register them?
- How is the autonomous agent loop (`_run_agent_loop`) driven, and what are the step limits?
- What steps are required to switch the active chat session to a specific file path?
- How is the LLM lazily loaded, ensuring the system prompt and tools are applied correctly?
- What must I know about the Human-In-The-Loop (HIL) gatekeeping when a tool is called?

## Not here
- The specific implementation details of LLM interaction are in the LLM classes ([ai/core/llms/base_llm.py](/ai/core/llms/base_llm.md)).
- The definition of individual tools and their execution logic resides in the tool registry ([ai/tools/tool_registry.py](/ai/tools/tool_registry.md)).
- The UI rendering and terminal interaction are handled by the UI orchestrator ([ai/services/ui_orchestrator.py](/ai/services/ui_orchestrator.md)).
- Session persistence logic is managed by the history manager ([ai/services/history_manager.py](/ai/services/history_manager.md)).

## How it works
### Initializing Configuration and Modules
1. `Program.__init__` sets up initial state variables.
2. `load_config(args)` calls `ProgramConfig.load(args)` to get `self.config`.
3. `load_config` then initializes `ModelOrchestrator`, `HistoryManager`, `ModuleRegistry`, and `UIOrchestrator` using the loaded configuration.
4. `init_config(args)` applies CLI arguments using `CliConfig.apply_cli_args_to_config` and iterates over CLI-specified modules to enable them in `self.config`.
5. `init_config` calls `self.modules.load_all()` and `_apply_knowledge_args` to process knowledge sources.

### Program Startup Sequence
1. `init_program()` calls `SessionManager.initialize_session_paths(self.config)` to determine session locations.
2. `self.history.initialize_session(session_paths)` sets up history persistence.
3. `self.ui.initialize(self.history.get_log_path())` initializes the UI using the history log path.
4. `load_tool_registry()` is called, which first registers system tools from `self.modules.tool_categories()`.
5. `load_and_register_user_tools` loads tools from the user directory into `self.tool_registry`.
6. `_load_vector_memory()` checks if the vector memory module is enabled; if so, it initializes it and registers memory-derived tools.
7. `_load_vector_memory()` also checks for configured knowledge sources and registers tools derived from the knowledge store.

### Chat Interaction Loop
1. `start_chat(user_input)` checks if `self.llm` is available; if not, it returns.
2. `ProcessManager.set_state("activity", "responding")` updates the system state.
3. `_setup_orchestrator()` creates the `StreamOrchestrator` by gathering components from `self.ui`.
4. `_run_agent_loop()` begins:
    a. It calls `self.llm.chat(self.chat.messages, stream=True, options=options)` to get a stream.
    b. `stream_orchestrator.run(stream)` processes the stream.
    c. If `stream_result.tool_calls` exist, `_process_tool_call` is called, and the loop continues.
    d. If no tool calls, and `stream_result.accumulated_text` exists, the text is added to `self.history`, and if `self.vector_memory` exists, memory is added.
    e. The loop breaks upon completion or interruption.
5. `_cleanup_after_turn()` is called in the `finally` block to reset the UI, save history, and finalize the chat state.

### Agent Execution Flow
1. `run_agent_turn(prompt, resume)` is the entry point for agent runs (e.g., from voice).
2. It initializes `VoiceAgentIO` and `_voice_agent` if they don't exist.
3. `self._voice_agent.run_loop(prompt, self._voice_agent_session)` executes the agent's cycle.
4. The result is processed, and `io.write(R.render_turn_summary(...))` displays the summary.

## Changing it
### Changing the Agent Loop Step Limit
1. Modify `MAX_STEPS_BEFORE_WARNING` inside `_run_agent_loop` to adjust the threshold.
2. If the warning message needs to change, update the string in `_inject_sentinel_warning`.
3. Ensure `_inject_sentinel_warning` correctly appends the system message to `self.chat.messages`.

### Modifying Tool Execution Permissions (HIL)
1. Change the condition in `_process_tool_call` to alter when `self._request_human_permission` is called (e.g., changing the list checked against `self.llm.HIL_TOOLS`).
2. If the permission logic changes, update the structure of the `result_data` returned when permission is denied.
3. Verify that `_record_interaction` correctly logs the final status (`DENIED` or success).

### Altering LLM Initialization Behavior
1. Change the logic inside `_ensure_llm_loaded` to alter how `self.models` is initialized (e.g., changing the default value for `server_mode`).
2. If the system prompt loading needs to change, modify the call to `PromptLoader.load_system_prompt`.
3. Ensure that if `self.llm_initialized` is set to `True`, the subsequent update to `self.models.llm.system_prompt` still occurs.

## Contracts & pitfalls
- The LLM is lazily loaded via `_ensure_llm_loaded`; accessing `self.llm` before configuration is complete will result in a dynamic load, which might incur latency.
- The agent loop (`_run_agent_loop`) relies on `stream_orchestrator.run(stream)` to correctly signal interruption via `stream_result.interrupted`.
- Tool execution requires careful handling of the HIL gatekeeper logic in `_process_tool_call` to ensure the correct path (`_request_human_permission` vs direct execution) is taken.
- The `_record_interaction` method assumes the tool result structure contains a `status` key for logging purposes.
- `run()` uses `alt_screen` which requires the terminal to be interactive; if not interactive, the header rendering might behave unexpectedly.

## Configuration
No configuration.
