## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Program** | [ai/program.py](/ai/program.py) |

This component serves as the primary orchestrator for the entire JARVIS system. Its core responsibility is to coordinate the complex interaction between various subsystems, including the Large Language Model (LLM), agentic decision-making, user interface feedback, and persistent session management. It manages the lifecycle of the application, from initial configuration loading to graceful shutdown.

It acts as the central controller within the application architecture. It initializes and manages key services such as the [ModelOrchestrator](/ai/core/llms/base_llm.md), [HistoryManager](/ai/services/history_manager.md), and [ToolRegistry](/ai/tools/tool_registry.md). It drives the main interaction loop by utilizing the [StreamOrchestrator](/ai/services/stream_orchestrator.md) to process LLM outputs and execute agentic actions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Program.__init__` | Method | Initializes core state variables, including `Chat`, `ToolRegistry`, and `VectorMemory`. |
| `Program.llm` | Property | Lazy-loads and returns the initialized `BaseModel` instance, ensuring the LLM is ready before access. |
| `Program.model_params` | Property | Retrieves the current configuration parameters used for LLM inference. |
| `Program.load_config` | Method | Loads the primary configuration object (`ProgramConfig`) and initializes core services like `ModelOrchestrator` and `HistoryManager`. |
| `Program.init_config` | Method | Applies CLI arguments to the configuration and triggers the loading of enabled modules. |
| `Program.init_program` | Method | Performs high-level setup, including session path initialization, UI initialization, and loading the dynamic tool registry. |
| `Program.start_chat` | Method | Executes the primary interaction turn, running the agent loop based on user input and managing streaming. |
| `Program.run` | Method | Starts the main operational loop, binds core events, and enters the interactive chat session. |
| `Program.shutdown` | Method | Executes a controlled shutdown sequence, terminating the LLM connection and releasing resources. |
| `Program.route_session` | Method | Switches the active chat session to a specified file path, loading historical context. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system operates around a state machine driven by the `run` method's event loop. The `start_chat` method drives the core agentic loop (`_run_agent_loop`), which iteratively calls the LLM, checks for tool calls, executes those tools via `ToolRegistry`, and updates the chat history until the LLM stream completes or is interrupted. Knowledge sources are loaded via `_load_vector_memory` and `_apply_knowledge_args`.
- **Side Effects:** Reads/writes to the filesystem (for session saving via [HistoryManager](/ai/services/history_manager.md) and tool loading via [DirectoryManager](/ai/services/directory_manager.md)). Interacts with the network via the LLM provider (handled by [BaseModel](/ai/core/llms/base_llm.md)). Mutates external state via console I/O (`func.out`, `input`).
- **Error Handling:** Catches `LLMAPIError` during chat turns to report remote API failures gracefully. Catches general `Exception` during chat turns to log critical errors and attempt LLM shutdown. The agent loop includes a sentinel warning mechanism (`_inject_sentinel_warning`) to prevent infinite loops.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `func.ALLOW_CLEAR_CONSOLE` — Controls whether the console is cleared at startup.

**Module Dependencies:**
- **Standard/External:** `os`, `traceback`, `uuid`, `gc`, `json`, `typing`.
- **Internal:** [Chat](/ai/chat/chat.md), [ChatRoles](/ai/chat/chat.md), [BaseModel](/ai/core/llms/base_llm.md), [ProgramConfig](/ai/config.md), [ProgramSetting](/ai/config.md), [Color](/ai/color.md), [LLMAPIError](/ai/core/llms/api_retry.md), [build_orchestrator](/ai/agents/agent.md), [VectorMemoryModule](/ai/modules/vector_memory/vector_memory_module.md), [VectorMemory](/ai/modules/vector_memory/vector_memory.md), [BaseVoiceModule](/ai/modules/voice/base_module.md), [ToolRegistry](/ai/tools/tool_registry.md), [DirectoryManager](/ai/services/directory_manager.md), [load_and_register_user_tools](/ai/tools/tool_loader.md), [SessionManager](/ai/services/session_manager.md), [PromptLoader](/ai/services/prompt_loader.md), [CliConfig](/ai/services/config_helper.md), [EventBinder](/ai/services/event_binder.md), [ModelOrchestrator](/ai/services/model_orchestrator.md), [HistoryManager](/ai/services/history_manager.md), [ModuleRegistry](/ai/services/module_registry.md), [UIOrchestrator](/ai/services/ui_orchestrator.md), [StreamOrchestrator](/ai/services/stream_orchestrator.md), [ProcessManager](/ai/services/process_manager.md), [ai.functions](/ai/functions.py).