## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Shell Tool | /ai/modules/tools_shell/tools.py |

This component provides a specialized tool, `execute_command`, designed to run arbitrary, non-interactive shell commands within the context of the project environment. Its primary responsibility is to execute system commands—such as running tests, Git operations, or build scripts—and reliably capture the standard output, standard error, and return code for subsequent processing by the AI agent.

This module functions as a critical execution layer within the application's service architecture. It abstracts the complexities of running external processes, ensuring that commands are executed in a controlled, non-blocking manner, which is vital for automated agent workflows. It relies on utilities from [ai/tools/base.md] for path resolution and tool registration.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `execute_command` | Function | Runs a shell command, replacing `@ROOT` with the project folder. Accepts `command`, optional `path`, and `timeout`. Returns a dictionary containing status, stdout, stderr, returncode, and the command executed. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `execute_command` function first resolves the project root and substitutes `@ROOT` placeholders in the provided command string. It then delegates the actual execution to `_run_non_interactive`, which sets up a specific environment (`_NON_INTERACTIVE_ENV`) to prevent interactive prompts. The execution is wrapped in a `try...except` block to handle `subprocess.TimeoutExpired` gracefully, returning a specific error message if the command exceeds the allotted time.
- **Side Effects:** The code interacts with the operating system by executing external shell commands via `subprocess.Popen` and `subprocess.run`. It modifies the environment variables for the spawned process.
- **Error Handling:** It explicitly catches `subprocess.TimeoutExpired`, providing a detailed error message related to non-interactive execution requirements. It also catches general `Exception` during execution.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `subprocess`, `typing`
- **Internal:** [ai/tools/base.md]
