## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **main** | [ai/main.py](/ai/main.py) |

This component serves as the primary entry point and orchestrator for the entire JARVIS system. Its core responsibility is to bootstrap the application environment, handle command-line argument parsing, perform critical system diagnostics, and manage the lifecycle of the main application loop, whether it is running as an interactive chat session, a background service, or a specific maintenance task.

It acts as the high-level controller, initializing and coordinating essential sub-systems such as the [DirectoryManager](/ai/services/directory_manager.md) and [ProcessManager](/ai/services/process_manager.md). By managing configuration loading via [ProgramConfig](/ai/config.md) and controlling the execution flow through the [Program](/ai/program.md) class, it ensures that the application transitions smoothly between startup, operational modes, and graceful shutdown sequences.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_project_version()` | Function | Reads the project version from the `pyproject.toml` file, providing a fallback if the file or version key is missing. |
| `check_dependencies()` | Function | Performs a diagnostic boot check, exiting the program if any core required Python modules are not found. |
| `hack_warnings()` | Function | Suppresses specific library-related warnings and configures logging filters to reduce console clutter during runtime. |
| `load_args()` | Function | Parses command-line arguments, returning the ArgumentParser object and the parsed Namespace. |
| `_instance_mode()` | Function | Determines the operational mode of the current instance (e.g., "chat", "server", "maintenance") based on parsed arguments. |
| `signal_exit_code()` | Function | Calculates the appropriate exit code upon receiving a system signal, distinguishing between interrupted and normal server shutdowns. |
| `run()` | Function | The main execution function that orchestrates dependency checks, configuration loading, manager initialization, and the primary application loop. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` function executes a sequential initialization process: argument parsing $\rightarrow$ dependency checking $\rightarrow$ warning suppression $\rightarrow$ configuration loading $\rightarrow$ manager initialization $\rightarrow$ mode detection $\rightarrow$ execution of either maintenance tasks or the main `prog.run()` loop. Signal handlers are registered to ensure graceful shutdown upon `SIGINT` or `SIGTERM`.
- **Side Effects:** Interacts with the filesystem (reading `pyproject.toml`), modifies global state (via `os.environ` in `hack_warnings`), interacts with the console (printing status/errors), and manages process lifecycle via `ProcessManager`.
- **Error Handling:** Catches general exceptions in `run()`, printing the traceback if `debug_console` is true, or printing a generic error message otherwise, before exiting with status code 1. It specifically handles `SystemExit` and `KeyboardInterrupt` gracefully.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TQDM_DISABLE` — Used by `hack_warnings()` to suppress progress bar output from third-party libraries.
- `BITSANDBYTES_NOWELCOME` — Used by `hack_warnings()` to suppress welcome messages from third-party libraries.
- `TRANSFORMERS_VERBOSITY` — Controls the verbosity level for the HuggingFace Transformers library.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `importlib.util`, `argparse`, `warnings`, `logging`, `traceback`, `time`, `signal`, `gc`, `re`, `pathlib`.
- **Internal:** [ai/services/directory_manager.py](/ai/services/directory_manager.md), [ai/services/process_manager.py](/ai/services/process_manager.md), [ai/config.py](/ai/config.md), [ai/entities/model_enums.py](/ai/entities/model_enums.md), [ai/functions.py](/ai/functions.md), [ai/color.py](/ai/color.md), [ai/program.py](/ai/program.md), [ai/cli_args.py](/ai/cli_args.md), [ai/system_service/runner.py](/ai/system_service/runner.md).
