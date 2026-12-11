# ai/cli/mcp.py (`ai/cli/mcp.py`)

This file handles the command-line interface (CLI) for managing MCP servers, allowing users to list, enable, or disable specific tools for agent runs.

## Look here to
- How do I list all configured MCP servers and their current enabled state?
- How do I permanently enable or disable an MCP server for all future agent runs?
- Where is the configuration file (`mcp_config.json`) for MCP servers managed?
- What is the entry point for running MCP commands from the CLI?

## Not here
- The definition of individual MCP server tools: managed in [ai/tools/mcp/__init__.md].
- The core logic for reading/writing the configuration file: handled by [ai/tools/mcp/config.md].
- The general CLI command registration mechanism: defined in [ai/cli/base.md].

## How it works
### Registering MCP Commands
1. `register` is called to set up the CLI structure, using `add_command` and `add_actions` from [ai/cli/base.md].
2. It defines subcommands for `list`, `enable NAME`, and `disable NAME`, setting the `mcp_action` default for each.

### Executing MCP Commands
1. The entry point is `mcp_command(prog, args, directory_manager)`.
2. If `action` is "list":
    a. `mcp_config.load_servers(directory_manager)` reads the configuration.
    b. `mcp_config.describe()` formats the server data into rows.
    c. The output iterates through rows, printing the name, state (green for enabled, dim for disabled), description, and command.
    d. The file paths are printed using `mcp_config.config_paths(directory_manager)`.
    e. The process exits successfully.
3. If `action` is "enable" or "disable":
    a. The code attempts to call `mcp_config.set_enabled(args.mcp_server, action == "enable", directory_manager)`.
    b. If a `KeyError` occurs (server not found), an error is printed, and the process exits with status 1.
    c. If successful, a confirmation message is printed, and the process exits successfully.

## Changing it
### Modifying the CLI structure for a new MCP action
1. Update the `register` function to add a new subcommand (e.g., `ai mcp status`).
2. Add the new action to the `actions` list in `register`.
3. Implement the logic for the new action within `mcp_command`, ensuring it calls appropriate functions from `ai.tools.mcp.config` or `ai.functions`.

## Contracts & pitfalls
- The `mcp_command` function relies on `args.mcp_action` being set correctly by the `register` function.
- If `mcp_config.set_enabled` raises a `KeyError`, the CLI must handle it by printing a specific error message and exiting with status 1.
- The output formatting in the "list" action relies on the structure returned by `mcp_config.describe()`.

## Configuration
No configuration.
