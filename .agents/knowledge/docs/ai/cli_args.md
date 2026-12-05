# CliArgs (`src/ai/cli_args.py`)

This file is responsible for parsing command-line arguments and dispatching the execution flow into Standalone, Server, or Client (Agent) modes.

## Look here to
- How do I start the JARVIS server mode?
- Where is the logic to decide if JARVIS should run as a server, client, or standalone task?
- How do I initiate a one-shot agent run from the CLI?
- What are the conditions under which the CLI falls back to a direct question (`ask`)?
- How is session resumption handled when using the `--resume` flag?
- How do I load context from a specific directory or file path via CLI arguments?

## Not here
- The specific logic for running maintenance tasks: handled by `ai/cli/run_maintenance`.
- The detailed implementation of the agent pipeline execution: handled by `ai/agents/agent.py` (via `run_one_shot`).
- The UI interaction for multi-turn chat: handled by `ai/agents/chat_ui/app.md`.
- The definition of specific task templates: located in the user tasks directory managed by `ai/services/directory_manager.md`.

## How it works
### Mode Dispatching Flow
1. `CliArgs.parse_args` is called, which first runs maintenance (`cli.run_maintenance`) and checks for print chat (`_is_print_chat`).
2. It checks for server/relay flags; if present, `_handle_server_mode` is called, and the process exits via `os._exit(0)`.
3. If not server mode, `cli.run_after_model` runs.
4. It defaults to local/direct task mode (`_handle_local_direct_mode`) by checking for various input flags (`--file`, `--task`, etc.).
5. It checks for agent execution flags (`args.agent` or `args.resume`); if present, `_handle_agent_mode` is called, and the process exits via `os._exit(0)`.
6. If no agent mode is triggered, `_has_message` runs, which processes piped input and direct messages, and finally calls `ask` if input exists.

### Server Mode Initialization Flow
1. `_handle_server_mode` checks for `--server` or `--relay`.
2. It retrieves `SERVER_HOST` and `SERVER_PORT` from `prog.config`.
3. It normalizes the relay URL and checks for self-relay conflicts.
4. It initializes `BrainHub` and sets up the orchestrator.
5. If a model is specified via `--model`, it attempts to load it into the hub.
6. It starts the idle unloader (`brain_hub.start_idle_unloader()`).
7. It loads all available modules (`prog.modules.load_all()`).
8. It instantiates `JarvisServerModule` and starts the server via `server.start()`.

### Agent Mode Execution Flow
1. `_handle_agent_mode` checks for `--resume`. If present, it calls `_resolve_resume_session` to get a `session_id`.
2. It determines `user_input` by prioritizing `--task_file`, then `--task` template, and finally piped stdin (`read_piped_stdin`).
3. If no input is found and stdin is interactive, `_handle_agent_chat` is called for interactive mode.
4. If input exists, a `session_id` is generated or used.
5. `run_one_shot` is called with the collected input, pipeline, and session ID.
6. The process exits using the exit code determined by `agent_exit_code` based on the run's `reason`.

## Changing it
### Modifying Server Startup Parameters
1. Update the logic within `_handle_server_mode` to read new configuration keys from `prog.config`.
2. Ensure any new required arguments are added to the argument parser structure (external to this file, likely in `ai/cli.py`).
3. Verify that `BrainHub` initialization correctly handles the new configuration parameters.

### Changing Agent Input Precedence
1. Modify the conditional logic in `_handle_agent_mode` to change the order of precedence for `taskfile`, `_task`, and piped input.
2. If changing precedence affects how `user_input` is constructed, update the logic in `_has_message` to reflect the new input combination.

## Contracts & pitfalls
- The server mode relies heavily on `prog.config` for `SERVER_HOST` and `SERVER_PORT`; failure to provide these results in hardcoded defaults.
- `_handle_agent_mode` assumes that if `sys.stdin.isatty()` and `sys.stdout.isatty()` are true, the user expects interactive mode if no input is provided.
- `_resolve_resume_session` requires an interactive terminal if `--resume` is used without an explicit ID.
- The exit codes in `AGENT_EXIT_CODES` must be strictly maintained for external process control.
- `_has_message` enforces that if images are present, the loaded LLM (`prog.llm`) must support vision, or it exits with an error.

## Configuration
- `ProgramSetting.SERVER_HOST`: Controls the host address for the server (Default: "0.0.0.0").
- `ProgramSetting.SERVER_PORT`: Controls the port for the server (Default: 9999).
- `ProgramSetting.SERVER_RELAY_URL`: Controls the default relay URL used by the server (Default: None).
- `args.output_file`: Controls if the program should write output to a specific file.
- `args.no_think_anim`: Controls whether the thinking animation should be hidden during direct ask.
- `args.no_out`: Controls whether the output should be suppressed during direct ask.
