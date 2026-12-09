# agent (`src/ai/cli/agent.py`)

This file defines the command-line interface structure for running the agent pipeline, supporting interactive chat, one-shot tasks, and session resumption.

## Look here to
- How do I run an interactive chat session using the agent?
- What arguments control resuming a previous agent session?
- Where can I specify a custom pipeline configuration for the agent run?
- How do I enable or disable sharing the chat session with the JARVIS server?
- How do I provide multiple knowledge folders to the agent run?

## Not here
- The core logic for running the agent pipeline itself is not defined here; this file only registers the CLI command.
- The definition of the `SUPPRESS` function is in [ai/cli/base.md](/ai/cli/base.md).

## How it works
### Registering the agent command
1. `register` is called, which uses `add_command` from `ai.cli.base` to create the main agent command structure.
2. `_add_options` is called on the new parser group to define arguments like `--resume`, `--pipeline`, `--session-id`, `--full-access`, `--no-share`, and `--knowledge`.
3. `parser.set_defaults(agent=True)` ensures the agent execution path is triggered when this command is used.

### Handling legacy flags
1. `add_legacy` is called to register deprecated flags (`--agent`, `--resume`, etc.) onto the parser.
2. `_add_options` is called again within `add_legacy` but with `hidden=True` to register these old flags without showing them in standard help output.

## Changing it
### Adding a new CLI option to the agent
1. Modify the `_add_options` function to include the new argument definition, specifying its type, action, and help text.
2. If the option is intended for legacy support, also call `add_legacy` and add the corresponding flag mapping to the `LEGACY` dictionary.
3. Update the `DESCRIPTION` string in the module-level constants to reflect the new functionality.

## Contracts & pitfalls
- The `LEGACY` dictionary maps old flags to the current command structure; ensure new flags are added to the primary argument definitions, not just the legacy map.
- The `--full-access` flag does not bypass permission checks from the MCP server.
- The `--no-share` flag prevents the web UI from seeing the chat session.

## Configuration
No configuration.
