# Program (`src/ai/program.py`)

This file serves as the main orchestrator for the JARVIS application, coordinating configuration loading, LLM initialization, tool registration, and managing the primary chat and agentic execution loops.

## Look here to
- How do I initialize the core services like `ModelOrchestrator` and `HistoryManager` from CLI arguments?
- Where is the logic for loading user-defined tools from the file system?
- How is the LLM lazily loaded and ensured to have the correct system prompt context?
- What is the flow for running an autonomous agent task triggered by the system?
- How do I modify the agent loop to handle step limits or interruptions?
- Where is the logic for enabling or disabling specific modules via CLI flags?

## Not here
- The specific implementation details of LLM API calls: handled by ([ai/core/llms/base_llm.py](/ai/core/llms/base_llm.md)).
- The definition of individual tools: registered via ([ai/tools/tool_registry.py](/ai/tools/tool_registry.md)) and loaded via ([ai/tools/tool_loader.py](/ai/tools/tool_loader.md)).
- The UI rendering logic: managed by ([ai/agents/chat_ui/renderer.py](/ai/agents/chat_ui/renderer.md)) and ([ai/agents/chat_ui/screen.py](/ai/agents/chat_ui/screen.md)).
- Session persistence details: handled by ([ai/services/session_manager.py](/ai/services/session_manager.md)).

## How it works
### Initializing Configuration and Modules
1. `Program.__init__` sets up initial state variables.
2. `load_config(args)` is called to load `ProgramConfig` and initialize `ModelOrchestrator`, `HistoryManager`, `ModuleRegistry`, and `UIOrchestrator`.
3. `init_config(args)` processes CLI arguments using `CliConfig.apply_cli_args_to_config`.
4. If CLI modules are specified, `self.config` is updated, and `self.modules.load_all()` is called, followed by `_apply_knowledge_args` to load knowledge sources if present.

### Program Startup Flow
1. `init_program()` is called, which uses `SessionManager.initialize_session_paths` to set up paths.
2. `self.history.initialize_session` loads history for the current session.
3. `self.ui.initialize` sets up the UI using the log path from history.
4. `load_tool_registry()` runs:
    a. System tools are registered based on `self.modules.tool_categories()`.
    b. User tools are loaded from the directory managed by `DirectoryManager().get_user_tools_directory()` and registered.
    c. `_load_vector_memory()` runs to initialize and register memory tools if the module is enabled.
    d. Knowledge tools are registered if the knowledge module has sources.

### Chat Interaction Loop
1. `start_chat(user_input)` is the entry point. It checks for LLM initialization.
2. `_setup_orchestrator()` gathers UI and voice components to create `StreamOrchestrator`.
3. `_run_agent_loop()` executes:
    a. It calls `self.llm.chat()` to get a stream.
    b. `stream_orchestrator.run(stream)` processes the stream.
    c. If `stream_result.tool_calls` exist, `_process_tool_call` is called, which may involve HIL permission checks before executing the tool via `self.tool_registry.execute_tool`. The loop continues.
    d. If no tool calls, the accumulated text is added to history, and the loop breaks.
4. `_cleanup_after_turn()` runs in the `finally` block to save history and reset the UI.

### Agent Execution Flow
1. `_handle_agent_run_requested(prompt)` is triggered by the chat event.
2. If `self.agent` is not set, `build_orchestrator(self)` creates it.
3. `self.agent.run_loop(prompt, uuid.uuid4())` executes the agent's decision cycle.
4. `run_agent_turn()` is used for voice input, which initializes `VoiceAgentIO` and runs the agent loop, returning a reason code.

## Changing it
### Modifying Tool Loading Sources
1. Update the path retrieval logic within `load_tool_registry` if the directory structure for user tools changes.
2. Ensure `DirectoryManager` is updated if the expected user tools directory location changes.
3. Verify that `load_and_register_user_tools` correctly handles the new directory structure.

### Changing LLM Initialization Behavior
1. Modify `_ensure_llm_loaded` to change how `PromptLoader.load_system_prompt` is called or what configuration keys it prioritizes.
2. Adjust the logic in `_ensure_llm_loaded` to change the default behavior of `server_mode(self.config)`.
3. If the lazy loading mechanism needs to change, modify the `LazyModel` usage in `_load_vector_memory`.

### Altering Agent Loop Constraints
1. Change `MAX_STEPS_BEFORE_WARNING` in `_run_agent_loop` to adjust the step limit.
2. Modify the logic inside `_run_agent_loop` to change the condition for breaking the loop (e.g., adding a new termination condition).
3. Adjust the sentinel warning message content in `_inject_sentinel_warning`.

## Contracts & pitfalls
- The LLM must be initialized via `_ensure_llm_loaded` before `start_chat` or any other method relying on `self.llm`.
- Tool execution in `_process_tool_call` relies on `self.tool_registry.requires_approval(name)` correctly reflecting the LLM's configuration or the tool's inherent sensitivity.
- The agent loop (`_run_agent_loop`) assumes that if `stream_result.tool_calls` is present, the next iteration must process those calls before proceeding to completion.
- `_cleanup_after_turn` must be called after every turn to ensure `self.history.save()` is executed, otherwise state is lost.
- The `run` method relies on `ai.agents.chat_ui.screen.alt_screen` to manage terminal state correctly; failure to handle `KeyboardInterrupt` properly can leave the terminal corrupted.

## Configuration
- `ProgramConfig`: Controls overall application settings loaded via `load_config`.
- `ProgramSetting.SYSTEM_PROMPT_FILE`: Controls the file path used by `PromptLoader.load_system_prompt` to get the system prompt.
- `ProgramSetting.MODEL_CONFIG_NAME`: Controls the name used by `ModelOrchestrator` to load the specific LLM configuration.
- `ProgramSetting.LTM_SCOPE`: Controls the scope key used when initializing `VectorMemoryModule` (default: "project").
- `func.ALLOW_CLEAR_CONSOLE`: A global flag determining if the console should be cleared upon startup.
