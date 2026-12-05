## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **main** | [ai/main.py](/ai/main.py) |

This component serves as the primary entry point and orchestrator for the entire JARVIS system. Its core responsibility is to bootstrap the application, manage the lifecycle of its various sub-systems, and handle command-line interactions. It initializes necessary services like `DirectoryManager` and `ProcessManager`, loads configuration, and manages the main execution loop, whether it be an interactive chat session, a background service, or a maintenance task.

Architecturally, `main` acts as the root controller. It coordinates high-level operations by calling initialization routines on components like [ai/config.md] for settings, [ai/services/directory_manager.md] for file system interaction, and [ai/program.md] to manage the core operational logic. It also sets up signal handlers to ensure graceful shutdown across all running processes.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_project_version()` | Function | Reads and returns the project version string from `pyproject.toml`, with fallback logic. |
| `check_dependencies()` | Function | Performs a diagnostic check to ensure all required external Python modules are installed, exiting if any are missing. |
| `hack_warnings()` | Function | Configures the runtime environment by setting specific environment variables and filtering warnings from third-party libraries. |
| `load_args()` | Function | Parses command-line arguments using `argparse`, providing a descriptive help message based on the current version. |
| `_instance_mode()` | Function | Determines the operational mode of the running instance (e.g., "chat", "server", "agent") based on parsed arguments. |
| `signal_exit_code()` | Function | Calculates the appropriate exit code upon receiving a system signal, distinguishing between interrupted and normal server shutdowns. |
| `run()` | Function | The main execution loop that orchestrates dependency checks, configuration loading, and delegates control to the appropriate operational path. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` function executes a sequence: argument parsing $\rightarrow$ dependency validation $\rightarrow$ warning suppression $\rightarrow$ configuration loading $\rightarrow$ initialization of `Program` and managers $\rightarrow$ mode detection $\rightarrow$ execution path selection (maintenance, server, or interactive run). Signal handlers are registered to intercept `SIGINT` and `SIGTERM` for controlled termination.
- **Side Effects:** Interacts with the filesystem (reading `pyproject.toml`), modifies global state (via `os.environ` and `logging` configuration), and controls process termination (`sys.exit`).
- **Error Handling:** Catches general exceptions in `run()`, printing detailed tracebacks only if the `debug_console` flag is set; otherwise, it prints a generic error message and exits with code 1.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `TQDM_DISABLE` — Used to suppress progress bar noise from the `tqdm` library.
- `BITSANDBYTES_NOWELCOME` — Used to suppress welcome messages from the `bitsandbytes` library.
- `TRANSFORMERS_VERBOSITY` — Controls the verbosity level for the Hugging Face Transformers library.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `importlib.util`, `argparse`, `warnings`, `logging`, `traceback`, `time`, `signal`, `gc`, `re`, `pathlib`.
- **Internal:** [ai/services/directory_manager.md], [ai/services/process_manager.md], [ai/config.md], [ai/entities/model_enums.md], [ai/functions.md], [ai/color.md], [ai/cli/knowledge_view.md], [ai/cli_args.md], [ai/program.md], [ai/system_service/runner.md].
