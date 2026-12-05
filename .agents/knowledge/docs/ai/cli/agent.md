# agent (`src/ai/cli/agent.py`)

This file registers and defines the command-line interface structure for running the AI agent pipeline, supporting interactive chat, one-shot tasks, and session resumption.

## Look here to
- How do I run the agent in interactive chat mode?
- What command-line flags control session resumption or pipeline selection?
- Where can I find the list of supported agent pipeline names?
- How do I enable or disable sharing the chat with the JARVIS server?
- How is the agent command registered with the main CLI parser?

## Not here
- The specific logic for running the agent pipeline itself: this file only registers the command.
- The definition of the `SUPPRESS` function: this is imported from [ai/cli/base.md](/ai/cli/base.md).
- The full list of available commands: this is managed by the parent parser passed into `register`.

## How it works
### Registering the Agent Command
1. `register` is called, which uses `add_command` from [ai/cli/base.md](/ai/cli/base.md) to create the `agent` command structure.
2. `_add_options` is called on the new parser group to define arguments like `--resume`, `--pipeline`, and `--knowledge`.
3. `parser.set_defaults(agent=True)` ensures the agent execution path is triggered when this command is used.

### Handling Legacy Flags
1. `add_legacy` is called to attach deprecated flags (like `--agent`) to the parser.
2. `_add_options` is called again within `add_legacy` but with `hidden=True` to register these legacy options internally.

## Changing it
### Adding a new agent pipeline option
1. Modify the `DESCRIPTION` string in `src/ai/cli/agent.py` to document the new pipeline name.
2. Update the logic that consumes the `--pipeline` argument (outside this file) to handle the new pipeline name.

### Changing the default behavior for session resumption
1. Modify the `DEFAULTS` dictionary in `src/ai/cli/agent.py` to change the default value for `resume` or `session_id`.
2. Ensure any downstream code relying on `DEFAULTS["resume"]` handles the new default state correctly.

## Contracts & pitfalls
- The `register` function expects a `subparsers` object and a `parent` parser object to correctly integrate the command.
- The `DEFAULTS` dictionary defines the initial state for the agent run; any downstream component relying on these defaults must be aware of the structure.
- The `LEGACY` dictionary maps old flags to current usage; if a legacy flag is used, the system relies on the logic in `add_legacy` to correctly map it.

## Configuration
No configuration.
