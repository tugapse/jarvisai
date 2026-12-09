# Shell tool: run non-interactive commands in the project (`src/ai/tools/shell/tools.py`)

This file provides the `execute_command` tool, which runs shell commands within the project environment without requiring interactive terminal input.

## Look here to
- How do I run a shell command in the project, specifying a working directory?
- What are the default timeout and output truncation settings for `execute_command`?
- How can I ensure a command runs without prompting for input (e.g., during `git commit`)?
- Where is the logic for killing a process tree if `execute_command` times out?

## Not here
- The definition of the `@tool` decorator: found in [ai/tools/base.md](/ai/tools/base.md).
- The implementation of path resolution: found in [ai/tools/base.md](/ai/tools/base.md) via `_resolve_path`.
- The specific structure of the returned dictionary: defined by the tool's return signature.

## How it works
### Executing a command
1. `execute_command` receives a `command` string and optional `path` and `timeout`.
2. The command string is modified to replace `@ROOT` and `@ROOT/` with the absolute path obtained from `get_project_root()`.
3. The working directory (`cwd_path`) is resolved using `_resolve_path(kwargs)`.
4. `_run_non_interactive` is called with the command, resolved path, and timeout.
5. If `_run_non_interactive` succeeds, the result is packaged: `status` is "SUCCESS" if `returncode` is 0, and the last `TAIL_CHARS` of `stdout` and `stderr` are included.
6. If `subprocess.TimeoutExpired` occurs, the result is a "FAILED" status detailing the timeout and the requirement to avoid interactive programs.
7. If any other exception occurs, the result is a "FAILED" status containing the exception string.

### Running the command non-interactively
1. `_run_non_interactive` copies the current environment variables (`os.environ.copy()`).
2. It updates this environment with `_NON_INTERACTIVE_ENV` to force non-interactive behavior (e.g., setting `PAGER` to `cat`, `GIT_TERMINAL_PROMPT` to "0").
3. It handles locale settings by ensuring `LC_MESSAGES` is set to "C" and removing `LANGUAGE`.
4. `subprocess.Popen` is called with `shell=True`, `cwd=cwd`, and the modified environment.
5. For POSIX systems, `start_new_session=True` is used; for others, process group creation flags are set.
6. `process.communicate(timeout=timeout)` is called.
7. If a timeout occurs, `_kill_process_tree` is called to terminate the entire process group, and `subprocess.TimeoutExpired` is raised.
8. Otherwise, the function returns the captured `stdout`, `stderr`, and `process.returncode`.

### Killing the process tree
1. `_kill_process_tree` checks `os.name`.
2. On POSIX systems, it uses `os.killpg(process.pid, signal.SIGKILL)` to kill the process group.
3. On non-POSIX systems, it executes `taskkill /F /T /PID <pid>` to forcefully terminate the process and its children.

## Changing it
### Modifying the default non-interactive environment
1. Update the `_NON_INTERACTIVE_ENV` dictionary in `src/ai/tools/shell/tools.py`.
2. Ensure any new environment variables are compatible with the subprocess execution context.

### Changing the output truncation size
1. Modify the `TAIL_CHARS` constant in `src/ai/tools/shell/tools.py`.
2. Verify that the change does not negatively impact the ability to capture critical error messages.

## Contracts & pitfalls
- Commands executed via `execute_command` must be non-interactive; attempting to run editors or password prompts will result in a timeout error.
- The tool relies on `get_project_root()` from [ai/tools/base.md](/ai/tools/base.md) to correctly resolve `@ROOT`.
- The output is truncated to the last `TAIL_CHARS` characters of stdout/stderr; this may hide early errors.
- The `_NON_INTERACTIVE_ENV` is critical; removing or altering its contents may cause commands to hang waiting for input.

## Configuration
No configuration.
