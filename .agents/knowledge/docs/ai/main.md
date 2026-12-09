# ai/main.py (`ai/main.py`)

This file serves as the primary entry point for the JARVIS system, handling argument parsing, dependency checks, configuration loading, and orchestrating the main execution loop or maintenance tasks.

## Look here to
- how to determine the project version from `pyproject.toml`
- what modules are required for the system to run (dependency check)
- how to initiate the system in server mode versus chat mode
- where to find the main execution flow for the chat interface
- how to handle graceful shutdown signals (SIGINT/SIGTERM)

## Not here
- The specific logic for managing file system operations: see [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The logic for managing background processes: see [ai/services/process_manager.md](/ai/services/process_manager.md).
- The definition of configuration settings: see [ai/config.md](/ai/config.md).
- The command-line argument parsing implementation: see [ai/cli_args.md](/ai/cli_args.md).

## How it works
### Initial Setup and Versioning
1. `get_project_version()` reads `pyproject.toml` to set `__version__`.
2. `check_dependencies()` verifies required modules (`colorama`, `prompt_toolkit`, `requests`) and exits if any are missing.
3. `hack_warnings()` sets environment variables and configures logging to suppress third-party noise.
4. `load_args()` parses command line arguments using `ai.cli.parse_args`.
5. `ProgramConfig.load(args=args)` loads the system configuration based on parsed arguments.
6. `Program()` and `prog.load_config(args=args)` initialize the core program object.

### Maintenance/Service Mode Flow
1. If `args.build_knowledge` is set, `ai.cli.knowledge_view.busy.start` is called to show preparation status.
2. If `args.service_run` is set, `ai.system_service.runner.prepare` is called.
3. `ProcessManager.set_state` is configured based on `_instance_mode(args, maintenance_keys)`.
4. `ProcessManager.start()` is called, leading to the execution of maintenance tasks via `cli_args_processor.parse_args`.
5. If `is_server` is true, `prog.modules.load_all()` is called, and the system reports being online.
6. The process exits with code 0.

### Standard Chat/Agent Flow
1. `ProcessManager.set_state` is configured based on `_instance_mode(args, maintenance_keys)`.
2. `ProcessManager.start()` is called.
3. Logging flags (`func.LOCK_LOG`, `func.LOCK_DEBUG`) are set based on `args.print_log` and `args.debug_console`.
4. If maintenance keys are not present, `prog.init_config(args=args)` and `prog.init_program()` are called.
5. `ProcessManager.set_state("activity", "ready")` is set.
6. `cli_args_processor.parse_args` is called, which leads to `prog.run()`.
7. Upon completion or error, `prog.shutdown()` and `process_manager.shutdown()` are called in the `finally` block.

## Changing it
### Modifying Startup Behavior for Knowledge Building
1. Modify the condition checking for `args.build_knowledge` within `run()` to trigger different setup routines.
2. Update the call to `ai.cli.knowledge_view.busy.start` if a different preparation message is required.
3. Ensure `ProcessManager.set_state` correctly reflects the "knowledge" mode if the logic is altered.

### Altering Signal Handling for Shutdown
1. Modify the `shutdown_handler` function to change the exit code logic, specifically the condition for `serving`.
2. Update the call to `signal.signal(signal.SIGINT, shutdown_handler)` if different signals need to be trapped.
3. Verify that `prog.shutdown()` is called correctly in the `finally` block for non-server processes.

## Contracts & pitfalls
- The system relies on `ai.config.ProgramConfig.load(args=args)` being called before any other component relies on loaded settings.
- Signal handlers (`shutdown_handler`) must correctly determine if the process is a server (`serving=True`) to return exit code 0 instead of `128 + signal_number`.
- The `ProcessManager.set_state` relies on the `maintenance_keys` list to correctly classify the running instance mode.
- If an exception occurs outside of `SystemExit` or `KeyboardInterrupt`, the system defaults to exiting with code 1, unless `args.debug_console` is true, in which case a full traceback is printed.

## Configuration
No configuration.
