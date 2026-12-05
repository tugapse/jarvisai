# Sessions (`src/ai/cli/sessions.py`)

This file defines the command-line interface structure and logic for listing saved agent sessions within the current working directory.

## Look here to
- How do I enable the `ai sessions list` command?
- Where is the logic to retrieve sessions from the current directory?
- How can I modify the output format when listing sessions?
- What happens if no agent sessions are found when running `ai sessions list`?

## Not here
- The core logic for managing or saving sessions: handled by [ai/agents/session_manager.md](/ai/agents/session_manager.md).
- The definition of the base command structure: handled by [ai/cli/base.md](/ai/cli/base.md).
- General utility output functions: handled by [ai/functions.md](/ai/functions.md).

## How it works
### Registering the 'sessions' command
1. `register` is called to create the main `sessions` command parser using `add_command` from `ai/cli/base.py`.
2. `add_actions` is used to attach actions to the parser.
3. A subcommand `list` is added to the actions, which sets the `list_sessions=True` default.

### Listing sessions
1. The `list_sessions` function is triggered when `args.list_sessions` is true.
2. `AgentSessionManager.list_sessions(os.getcwd())` is called to fetch sessions from the current working directory.
3. If `sessions` is empty, `func.out` is called to report "No agent sessions found." and `sys.exit(0)` terminates.
4. If sessions exist, a header is printed, and the function iterates through `sessions`, printing the `session_id` and `user_request` for each.
5. `sys.exit(0)` terminates after listing.

## Changing it
### Modifying session listing behavior
1. Modify the `list_sessions` function in `src/ai/cli/sessions.py`.
2. Change the call to `AgentSessionManager.list_sessions(os.getcwd())` if sessions should be retrieved from a different location.
3. Adjust the logic inside `list_sessions` to handle the returned session structure differently.

## Contracts & pitfalls
- The `list_sessions` function relies on `AgentSessionManager.list_sessions` returning a list of dictionaries containing at least `'session_id'`.
- The function assumes that if `args.list_sessions` is true, the execution should result in a clean exit (`sys.exit(0)`).
- The `list_sessions` function uses `os.getcwd()` as the directory context for session retrieval.

## Configuration
No configuration.
