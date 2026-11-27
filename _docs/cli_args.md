## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| CliArgs | /ai/cli_args.py |

This component is the primary entry point for command-line interface (CLI) argument parsing and dispatching within the JARVIS application. Its core responsibility is to analyze the user's invocation arguments to determine the intended operational mode: Standalone task execution, Server mode (Brain Hub), Client mode, or Agent interaction.

It acts as the main controller layer, orchestrating the flow of execution by routing control to specialized handlers based on the parsed arguments. It coordinates initialization across various services, such as [DirectoryManager](/ai/services/directory_manager.md) and manages the transition between different operational states like [Program](/ai/program.md) execution or [BrainHub](/ai/modules/server/brain_hub.md) startup.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `CliArgs` | Class | Orchestrates CLI input, handling mode dispatching and ensuring proper initialization based on user intent. |
| `CliArgs.parse_args` | Method | The main dispatcher. Analyzes arguments to decide if JARVIS acts as a Brain (Server), a Body (Client), or a Standalone agent. |
| `CliArgs._handle_server_mode` | Method | Initializes and starts the JARVIS server mode, setting up the [BrainHub](/ai/modules/server/brain_hub.md). |
| `CliArgs._handle_local_direct_mode` | Method | Handles the standard non-agent loop for one-shot tasks and context loading by checking for various input sources. |
| `CliArgs._handle_agent_mode` | Method | Handles the execution of the agent pipeline using a specified or default pipeline configuration, managing session IDs. |
| `CliArgs._is_print_chat` | Method | Prints the content of a specified chat log file to the console. |
| `CliArgs._has_output_files` | Method | Checks for output file arguments and sets the program's output configuration. |
| `CliArgs._has_folder` | Method | Loads content from a specified directory into the chat context. |
| `CliArgs._has_file` | Method | Loads content from one or more specified files into the chat context. |
| `CliArgs._has_image` | Method | Adds image file paths to the chat context for multimodal processing. |
| `CliArgs._has_task_file` | Method | Loads the content of a specific task file into the chat context. |
| `CliArgs._has_task` | Method | Loads a predefined task template from the configured tasks directory into the chat context. |
| `CliArgs._has_message` | Method | Handles the final user message input, including piped stdin, and initiates the direct ask process. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `parse_args` method sequentially checks for maintenance commands, then dispatches to server mode, local direct mode, or agent mode based on flag presence. Agent mode handles complex input aggregation (task files, piped stdin, direct messages) before invoking `run_one_shot`. Session resumption logic in `_resolve_resume_session` interacts with [AgentSessionManager](/ai/agents/session_manager.md) to find or prompt for a session ID.
- **Side Effects:** Reads/writes to the filesystem (via `func.read_file`, `ConsoleChatReader`), interacts with the network (when starting the server via `JarvisServerModule`), spawns processes (`os._exit`), and mutates external state (setting `ProcessManager` state).
- **Error Handling:** Catches `KeyboardInterrupt` in server mode for graceful shutdown. In agent mode, it catches `ValueError` and general `Exception` during `run_one_shot` to exit with appropriate error codes. File operations handle missing files by exiting.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `argparse`, `os`, `sys`, `uuid`, `traceback`, `typing`.
- **Internal:** [AgentSessionManager](/ai/agents/session_manager.md), [BrainHub](/ai/modules/server/brain_hub.md), [ProcessManager](/ai/services/process_manager.md), [ProgramConfig](/ai/config.md), [ProgramSetting](/ai/config.md), [ChatRoles](/ai/chat/chat.md), [BaseModel](/ai/core/llms/base_llm.md), [Color](/ai/color.md), [ask](/ai/direct.md), [read_piped_stdin](/ai/stdin_reader.md), [AgentOrchestrator](/ai/agents/agent.md), [LLMConnector](/ai/agents/agent.md), [ToolRegistry](/ai/agents/agent.md), [load_pipeline_config](/ai/agents/agent.md), [build_orchestrator](/ai/agents/agent.md), [Program](/ai/program.md), [DirectoryManager](/ai/services/directory_manager.md), [load_and_register_user_tools](/ai/tools/tool_loader.md), [ai.cli](/ai/cli.md), [ai.functions](/ai/functions.md).