# Sessions (`src/ai/cli/sessions.py`)

This file defines the command-line interface structure for managing saved agent sessions, allowing users to list sessions in the current directory or view currently running instances.

## Look here to
- How do I add a new command to list sessions in a specific directory?
- Where is the logic to list all saved agent sessions in the current working directory?
- How can I modify the behavior when no agent sessions are found?
- How is the `ai sessions running` command implemented, and how does it relate to `ai ps`?
- Where is the legacy support for `--list-sessions` defined?

## Not here
- The core logic for managing or loading sessions is in [ai/agents/session_manager.md](/ai/agents/session_manager.md).
- The definition of command actions and argument parsing is handled by [ai/cli/base.md](/ai/cli/base.md).
- The JSON output functionality for running sessions is provided by [ai/cli/ps.md](/ai/cli/ps.md).

## How it works
### Registering Session Commands
1. `register` is called to set up the `sessions` command group under the main subparsers.
2. `add_command` creates the main `sessions` parser, and `add_actions` retrieves the associated actions.
3. `add_command` is used to define the `list` subcommand, setting `list_sessions=True` upon execution.
4. `add_command` is used to define the `running` subcommand, which sets `list_running=True` and hooks into `ps.add_json_option`.
5. `add_legacy` registers the deprecated `--list-sessions` and `-ls` flags.

### Listing Local Sessions
1. The `list_sessions` function is executed when `args.list_sessions` is true.
2. It calls `AgentSessionManager.list_sessions(os.getcwd())` to retrieve sessions from the current directory.
3. If `sessions` is empty, `func.out` reports "No agent sessions found." and `sys.exit(0)` terminates.
4. Otherwise, it iterates through the sessions, printing the Session ID and User Request using `func.out`.

## Changing it
### Adding a new session listing command
1. Modify the `register` function to add a new `add_command` entry under the `actions` parser.
2. Define the new subcommand's help text and usage.
3. Set the appropriate default value in the new command's `set_defaults` call.
4. If the new command requires custom logic, implement a new handler function and add it to `MAINTENANCE`.

## Contracts & pitfalls
- The `list_sessions` function assumes that `AgentSessionManager.list_sessions` correctly reads session files from the directory passed to it (currently `os.getcwd()`).
- The `list_sessions` function relies on `ai.functions.out` for standardized output formatting.
- The `list_sessions` function terminates execution via `sys.exit(0)` upon completion or failure to find sessions.
- The `running` command delegates its listing functionality to `ai/cli/ps.py` via `ps.add_json_option`.

## Configuration
No configuration.
