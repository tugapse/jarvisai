## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| CliArgs | [ai/cli_args.py](/ai/cli_args.py) |

This component is responsible for parsing and dispatching the execution flow based on command-line interface (CLI) arguments. Its primary responsibility is to interpret user intent—whether the application should run as a standalone task executor, a persistent server (Brain), or a client interacting with a remote service. It acts as the central routing mechanism for the entire application lifecycle.

This class fits into the application's core entry point and control layer. It orchestrates the initialization of various services, such as the [ai/services/directory_manager.md] for file operations, and delegates execution to specialized modes like the server handling in [ai/modules/server/brain_hub.md] or the agent execution pipeline managed via [ai/agents/agent.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `CliArgs` | Class | Main orchestrator for CLI input. Handles mode dispatching and ensures proper initialization based on the user's intent. |
| `parse_args` | Method | The main dispatcher. Analyzes arguments to decide if JARVIS acts as a Brain (Server), a Body (Client), or a Standalone agent. |
| `_handle_server_mode` | Method | Initializes and starts the JARVIS server mode. |
| `_handle_local_direct_mode` | Method | The standard non-agent loop for one-shot tasks and context loading. |
| `_handle_agent_mode` | Method | Handles the execution of the agent pipeline using a specified or default pipeline configuration. |
| `_is_print_chat` | Method | Prints the content of a specified chat log file to the console. |
| `_has_output_files` | Method | Checks for output file arguments and sets the program's output configuration. |
| `_has_folder` | Method | Loads content from a specified directory into the chat context. |
| `_has_file` | Method | Loads content from one or more specified files into the chat context. |
| `_has_image` | Method | Adds image file paths to the chat context for multimodal processing. |
| `_has_task_file` | Method | Loads the content of a specific task file into the chat context. |
| `_has_task` | Method | Loads a predefined task template from the configured tasks directory into the chat context. |
| `_has_message` | Method | Handles the final user message input, including piped stdin, and initiates the direct ask process. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `parse_args` method sequentially checks for maintenance commands, server mode flags, and agent execution flags. If no special mode is detected, it proceeds through a series of checks (`_has_output_files`, `_has_file`, etc.) to build the initial context. If context is built or a message is present, it calls `ask` to execute the final query. Agent mode involves complex session resolution (`_resolve_resume_session`) before running a one-shot or interactive chat loop.
- **Side Effects:** Interacts with the filesystem (reading task files, loading folders, writing output files), interacts with the network (when starting the server mode), and mutates the state of the `Program` instance.
- **Error Handling:** Catches `KeyboardInterrupt` in server mode for graceful shutdown. It explicitly checks for missing files and raises `SystemExit` upon failure to find required tasks or images. Agent mode catches `ValueError` and general `Exception` during orchestration, logging the traceback before exiting.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `argparse`, `os`, `sys`, `uuid`, `typing`, `pathlib`.
- **Internal:** [ai/agents/session_manager.md], [ai/modules/server/brain_hub.md], [ai/modules/server/relay.md], [ai/services/process_manager.md], [ai/config.md], [ai/chat/chat.md], [ai/core/llms/base_llm.md], [ai/color.md], [ai/direct.md], [ai/stdin_reader.md], [ai/agents/agent.md], [ai/program.md], [ai/services/directory_manager.md], [ai/tools/tool_loader.md], [ai/cli.md], [ai/functions.md].
