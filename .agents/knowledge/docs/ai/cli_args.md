# CliArgs (`src/ai/cli_args.py`)

This file orchestrates the entire command-line interface (CLI) execution flow, determining whether JARVIS runs as a Server (Brain), Client (Body), or a Standalone agent based on parsed arguments.

## Look here to
- How to initiate the JARVIS server mode using `--server` or `--relay`.
- How to run a single, non-interactive agent task using `--task` or `--task-file`.
- Where to find the logic for resuming a previous agent session using `--resume`.
- How to process input from piped standard input (`stdin`) when running in direct or agent mode.
- Where to check for multimodal input like images (`--image`) or folder contents (`--load-folder`).

## Not here
- The specific logic for running maintenance tasks: handled by `ai/cli/__init__.py` (`ai/cli/__init__.md`).
- The detailed implementation of the BrainHub or ServerModule: found in `ai/modules/server/brain_hub.py` (`ai/modules/server/brain_hub.md`) and `ai/modules/server/server_module.py` (`ai/modules/server/server_module.md`).
- The definition of the AgentOrchestrator or ToolRegistry: found in `ai/agents/agent.py` (`ai/agents/agent.md`).
- The UI logic for interactive chat: handled by `ai/agents/chat_ui/app.py` (`ai/agents/chat_ui/app.md`).

## How it works
### Mode Dispatching Flow
1. `CliArgs.parse_args` is called, which first runs maintenance (`cli.run_maintenance`) and checks for print chat (`_is_print_chat`).
2. It checks for Server Mode (`--server` or `--relay`); if present, `_handle_server_mode` runs, and the process exits immediately (`os._exit(0)`).
3. If not server mode, `cli.run_after_model` runs.
4. It checks for Agent Mode (`args.agent` or `args.resume`); if present, `_handle_agent_mode` runs, and the process exits immediately (`os._exit(0)`).
5. If neither server nor agent mode is active, it proceeds to check for direct input (`_has_message`), which calls `ask` if input is present.

### Server Mode Flow
1. `_handle_server_mode` checks for `--server` or `--relay`.
2. It retrieves `SERVER_HOST` and `SERVER_PORT` from `prog.config`.
3. It normalizes the relay URL and checks for self-relay conflicts.
4. A `BrainHub` is initialized, and if a relay is present, it checks the remote API level.
5. If `--model` is provided, `brain_hub.get_brain` is called; otherwise, it starts in Standby Mode.
6. `brain_hub.start_idle_unloader` is called.
7. If `prog.modules` exist, `prog.modules.load_all()` is called.
8. `JarvisServerModule` is instantiated, initialized, and `ProcessManager.set_state` is called.
9. `brain_hub._publish_activity()` is called, blocking until shutdown, and `server.start()` begins the server loop.

### Agent Mode Flow (One-Shot/Task)
1. `_handle_agent_mode` checks for `--resume`; if present, `_resolve_resume_session` is called to get a `session_id`.
2. It reads content from `--task-file` or `--task` (if found in the user tasks directory).
3. It reads piped input using `read_piped_stdin`.
4. All inputs are concatenated into `user_input`.
5. If no input exists, it checks if the terminal is interactive; if so, it calls `_handle_agent_chat` (interactive mode).
6. If input exists, a `session_id` is generated or used.
7. `run_one_shot` is called with the combined input, pipeline, and session ID.
8. The process exits using the exit code determined by `agent_exit_code` based on the result's `reason`.

## Changing it
### Changing Server Host/Port Defaults
1. Modify the default values for `ProgramSetting.SERVER_HOST` or `ProgramSetting.SERVER_PORT` within `ai/config.py` (`ai/config.md`).
2. Update the default values used in `_handle_server_mode` if they are hardcoded (e.g., `9999`).

### Adding a New Input Type for Direct Mode
1. Implement a new private method in `CliArgs` (e.g., `_has_new_input`).
2. Call this new method within `_handle_local_direct_mode`.
3. Update `_has_message` to check for the new input type and incorporate it into the `should_ask` logic.

## Contracts & pitfalls
- Server mode relies on `prog.config` having valid `SERVER_HOST` and `SERVER_PORT` settings, defaulting to "0.0.0.0" and 9999 respectively.
- The server mode checks for self-relay conflicts using `is_self_relay` from `ai/modules/server/relay.py` (`ai/modules/server/relay.md`).
- Agent mode relies on `ai/agents/session_manager.py` (`ai/agents/session_manager.md`) to correctly list sessions in the current working directory for `--resume`.
- The `_handle_agent_mode` logic assumes that if input is present, the process should run a one-shot, unless the terminal is interactive, in which case it defaults to chat mode.
- The `_is_print_chat` function relies on the file structure `logs/chat` relative to the script location.

## Configuration
- `ProgramSetting.SERVER_HOST`: Controls the host address for the JARVIS server (Default: "0.0.0.0").
- `ProgramSetting.SERVER_PORT`: Controls the port for the JARVIS server (Default: 9999).
- `ProgramSetting.SERVER_RELAY_URL`: Controls the default relay URL used when starting the server (Default: None).
