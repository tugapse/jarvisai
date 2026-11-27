## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools.py** | [modules/tools_shell/tools.py](/modules/tools_shell/tools.py) |

This component provides a robust, non-interactive interface for executing arbitrary shell commands within the context of the project environment. Its primary responsibility is to abstract the complexities of running external processes, ensuring that commands execute reliably without requiring human intervention, which is crucial for automated workflows like testing, building, or version control operations.

It functions as a core utility service within the application architecture. It relies on path resolution provided by [ai.tools.base](/ai/tools/base.md) to correctly map abstract paths like `@ROOT` to the actual project directory. By enforcing non-interactive execution via environment manipulation, it ensures that the agent pipeline remains fully automated, complementing other tools like [ai.tools.base](/ai/tools/base.md) for foundational operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `execute_command` | Function | Runs a shell command in the project, returning a dictionary containing status, stdout, stderr, and returncode. Accepts `command`, `path`, and `timeout` as keyword arguments. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `execute_command` function first resolves the project root and substitutes `@ROOT` in the provided command string. It then delegates the actual execution to `_run_non_interactive`. This helper function sets up a specific environment (`_NON_INTERACTIVE_ENV`) to prevent interactive prompts (e.g., setting `PAGER` to `cat` and `GIT_TERMINAL_PROMPT` to `0`). It uses `subprocess.Popen` with `stdin=subprocess.DEVNULL` to ensure the process is fully detached. If a timeout occurs, it explicitly calls `_kill_process_tree` to terminate the entire process group.
- **Side Effects:** Spawns external processes (`subprocess.Popen`), reads/writes to the filesystem (via `cwd`), and modifies the process environment variables.
- **Error Handling:** Catches `subprocess.TimeoutExpired` to return a specific failure message detailing the non-interactive execution requirement. It also catches general `Exception`s during execution. `_kill_process_tree` handles cleanup for timeouts on both POSIX and Windows systems.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `subprocess`, `typing`
- **Internal:** [ai.tools.base](/ai/tools/base.md)