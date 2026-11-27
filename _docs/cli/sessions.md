## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ai/cli/sessions.py** | [cli/sessions.py](/cli/sessions.py) |

This component is responsible for implementing the command-line interface (CLI) functionality related to managing saved agent sessions. Its primary responsibility is to provide users with a mechanism to list existing sessions within the current working directory and to resume a specific session by ID.

It acts as a controller layer within the application architecture. It interfaces with the `AgentSessionManager` (from `ai.agents.session_manager`) to handle the business logic of session retrieval, while using `ai.cli.base` utilities to register the commands (`list`, `--resume`) with the main CLI parser structure.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the `sessions` command structure with the provided subparsers object. |
| `add_legacy` | Function | Adds legacy command-line arguments (`--list-sessions`, `-ls`) to a parser object. |
| `list_sessions` | Function | Handles the execution logic for listing agent sessions, reading the current directory, and printing session details. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `list_sessions` function checks the `args.list_sessions` flag. If true, it calls `AgentSessionManager.list_sessions(os.getcwd())` to retrieve sessions from the current directory. It then iterates over the results, printing the session ID and associated user request using `func.out`.
- **Side Effects:** Reads the current working directory via `os.getcwd()`. Writes output to standard output via `func.out`. Exits the program using `sys.exit(0)` upon completion or if no sessions are found.
- **Error Handling:** If `AgentSessionManager.list_sessions` returns an empty list, it prints an "INFO" message and exits cleanly with status 0.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`
- **Internal:** [ai.cli.base](/ai/cli/base.md), [ai.functions](/ai/functions.md), [ai.agents.session_manager](/ai/agents/session_manager.md)