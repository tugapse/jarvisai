## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| sessions | [ai/cli/sessions.py](/ai/cli/sessions.py) |

This component is responsible for defining and registering the command-line interface (CLI) functionality related to managing saved agent sessions. Its primary responsibility is to provide users with a way to list existing sessions within the current working directory and to allow for resuming a specific session via command arguments.

This module acts as a CLI entry point for session management. It integrates with the broader application architecture by utilizing the session management logic found in [ai/agents/session_manager.md] to retrieve session data. It hooks into the main CLI parsing structure defined in [ai/cli/base.md] to expose the `sessions` command to the user.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the `sessions` command structure with the provided subparsers object. |
| `add_legacy` | Function | Adds legacy command-line arguments (`--list-sessions`, `-ls`) to a parser object. |
| `list_sessions` | Function | Lists all active agent sessions found in the current working directory, exiting upon completion. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `list_sessions` function checks the `list_sessions` flag. If true, it calls `AgentSessionManager.list_sessions` using the current working directory (`os.getcwd()`). It then iterates over the returned sessions, printing the session ID and associated user request to standard output.
- **Side Effects:** Reads the current working directory via `os.getcwd()`. Writes output to standard output using `ai.functions.out`. Exits the process using `sys.exit(0)` upon completion or if no sessions are found.
- **Error Handling:** It explicitly checks if `sessions` is empty and prints an "INFO" message before exiting gracefully if no sessions are found.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`
- **Internal:** [ai/cli/base.md], [ai/functions.md], [ai/agents/session_manager.md]
