## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Program | [ai/program.py](/ai/program.py) |

This component serves as the primary orchestrator for the entire JARVIS application. Its core responsibility is to manage the lifecycle of the AI system, coordinating interactions between the Language Model (LLM), various specialized services (like session management, history tracking, and UI), and external tools. It initializes the entire application state, from configuration loading to the main interactive chat loop.

Architecturally, `Program` acts as the central controller, integrating components from nearly every subsystem. It relies on [ai/services/model_orchestrator.md] for LLM management, [ai/services/history_manager.md] for persistence, [ai/services/ui_orchestrator.md] for user feedback, and [ai/tools/tool_registry.md] to manage available functions. It drives the agentic loop by coordinating the [ai/services/stream_orchestrator.md] during user interaction.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Program` | Class | Main orchestrator for JARVIS. Coordinates services to handle LLM logic, Hardware modules, UI feedback, and Session persistence. |
| `llm` | Property | Standard lazy-loader for the local LLM. Ensures the LLM is loaded before returning it. |
| `model_params` | Property | Retrieves the current configuration parameters for the LLM. |
| `load_config` | Function | Loads the primary configuration object from provided arguments or defaults. Initializes the ModelOrchestrator, HistoryManager, ModuleRegistry, and UIOrchestrator. |
| `init_config` | Function | Processes CLI arguments to update the configuration and loads all enabled modules. |
| `init_program` | Function | Performs high-level program initialization: setting up session paths, initializing the UI, and loading the dynamic tool registry. |
| `start_chat` | Function | Executes interaction turns with the LLM using an Autonomous Agent Loop. Handles user input, orchestrates the streaming process, and manages the loop lifecycle. |
| `run` | Function | Starts the main operational loop of the JARVIS program. Binds core events, initializes the UI, and enters the main chat loop, handling graceful shutdown upon interruption. |
| `shutdown` | Function | Performs a controlled and aggressive shutdown of all running services, ensuring the LLM connection is properly terminated and memory is released. |
| `route_session` | Function | Switches the active chat session to a specified file path, loading history from it. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` method establishes event bindings and enters the main `chat.loop()`. The `start_chat` method drives the agent loop, which iteratively calls the LLM, processes tool calls via `_process_tool_call`, and updates the history. The `_load_vector_memory` method dynamically checks module enablement to initialize memory and register derived tools.
- **Side Effects:** Interacts with the filesystem (session saving/loading via [ai/services/session_manager.md], tool loading via [ai/services/directory_manager.md]), network (via LLM calls), and standard input/output (console interaction via `input()` and `func.out`).
- **Error Handling:** Catches `LLMAPIError` during chat turns to report remote API failures gracefully. General exceptions during chat are caught, logging the full traceback and triggering LLM shutdown.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `func.ALLOW_CLEAR_CONSOLE` — Controls whether the console is cleared at startup.
- `ProgramConfig` — Used to load and manage all application settings.

**Module Dependencies:**
- **Standard/External:** `os`, `uuid`, `gc`, `json`, `typing`
- **Internal:** [ai/chat/chat.md], [ai/core/llms/base_llm.md], [ai/config.md], [ai/color.md], [ai/core/llms/api_retry.md], [ai/agents/agent.md], [ai/modules/vector_memory/vector_memory_module.md], [ai/modules/vector_memory/vector_memory.md], [ai/tools/tool_registry.md], [ai/services/directory_manager.md], [ai/tools/tool_loader.md], [ai/services/session_manager.md], [ai/services/prompt_loader.md], [ai/services/config_helper.md], [ai/services/event_binder.md], [ai/services/model_orchestrator.md], [ai/services/history_manager.md], [ai/services/module_registry.md], [ai/services/ui_orchestrator.md], [ai/services/stream_orchestrator.md], [ai/services/process_manager.md], [ai/functions.md], [ai/core/lazy_model.md], [ai/chat/chat_command_interceptor.md]
