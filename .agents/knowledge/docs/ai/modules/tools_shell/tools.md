# Shell tool: run non-interactive commands in the project (`src/ai/modules/tools_shell/tools.py`)

This file provides the `execute_command` tool, which runs arbitrary shell commands within the project environment without requiring interactive input.

## Look here to
- How do I run a shell command in the project using the `execute_command` tool?
- Where is the logic for ensuring commands run non-interactively defined?
- How can I specify a custom working directory or timeout for a shell command execution?
- What happens if the command execution times out or fails?

## Not here
- The definition of the `@tool` decorator: found in [ai/tools/base.md](/ai/tools/base.md).
- The function `get_project_root`: found in [ai/tools/base.md](/ai/tools/base.md).
- The path resolution utility `_resolve_path`: found in [ai/tools/base.md](/ai/tools/base.md).

## How it works
### Executing a command
1. `execute_command` receives `command`, `path`, and `timeout` from `kwargs`.
2. The `command` string is modified by replacing `@ROOT` and `@ROOT/` with the absolute project root path obtained via `get_project_root()`.
3. The target working directory (`cwd_path`) is resolved using `_resolve_path(kwargs)`.
4. `_run_non_interactive` is called with the processed command, `cwd_path`, and `timeout`.
5. If `_run_non_interactive` succeeds, the result is formatted: `status` is "SUCCESS" if `returncode` is 0, and stdout/stderr are truncated to the last 2000 characters.
6. If `subprocess.TimeoutExpired` occurs, the result is a "FAILED" status detailing the timeout and advising against interactive programs.
7. If any other `Exception` occurs, the result is a "FAILED" status containing the exception message.

### Running the command process
1. `_run_non_interactive` copies the current environment and updates it with `_NON_INTERACTIVE_ENV`.
2. It handles environment variable cleanup, specifically ensuring `LANG` is set correctly if `LC_ALL` is present.
3. `subprocess.Popen` is called with `shell=True`, setting `stdin=subprocess.DEVNULL`, and piping stdout/stderr.
4. For POSIX systems, `start_new_session=True` is set; for Windows, process group creation flags are used.
5. `process.communicate(timeout=timeout)` is called.
6. If a timeout occurs, `_kill_process_tree` is called to terminate the entire process group, and `subprocess.TimeoutExpired` is raised.
7. If successful, `(stdout, stderr, process.returncode)` are returned.

## Changing it
### Modifying non-interactive environment settings
1. Edit the `_NON_INTERACTIVE_ENV` dictionary in `src/ai/modules/tools_shell/tools.py`.
2. Add or change keys like `GIT_PAGER` or `DEBIAN_FRONTEND` to enforce different shell behaviors.
3. Ensure any new environment variable is compatible with the expected shell execution context.

### Changing the command output truncation limit
1. Modify the hardcoded limit `2000` within the `execute_command` function return block.
2. This change affects how much of `stdout` and `stderr` are returned in the final result dictionary.

## Contracts & pitfalls
- Commands run via `execute_command` must be non-interactive; attempting to run editors or pagers will likely result in a timeout error.
- The `_NON_INTERACTIVE_ENV` is critical for preventing prompts; modifying it without understanding its purpose (e.g., `GIT_TERMINAL_PROMPT: "0"`) can break standard tool execution.
- The command string is modified by replacing `@ROOT` with the absolute project root path before execution.
- The `_run_non_interactive` function ensures the entire process group is killed upon timeout using `_kill_process_tree`.

## Configuration
No configuration.
