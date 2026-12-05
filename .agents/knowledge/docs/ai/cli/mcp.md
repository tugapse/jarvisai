# ai/cli/mcp.py (`ai/cli/mcp.py`)

This file registers and handles the command-line interface for managing MCP (Multi-Component Platform) servers, allowing users to list, enable, or disable them globally.

## Look here to
- How do I list all configured MCP servers and their current enabled state?
- How do I enable a specific MCP server (e.g., playwright) for all future agent runs?
- How do I disable an MCP server globally?
- Where is the configuration file (`mcp_config.json`) for MCP servers managed?

## Not here
- The core logic for reading/writing the configuration file is in [ai/tools/mcp_config.md](/ai/tools/mcp_config.md).
- The definition of the command structure is handled by [ai/cli/base.md](/ai/cli/base.md).
- Agent-side functions to check or enable servers during a run are in [ai/functions.md](/ai/functions.md).

## How it works
### Listing configured MCP servers
1. `mcp_command` is called with `action="list"`.
2. It calls `mcp_config.load_servers(directory_manager)` to retrieve the server configurations.
3. `mcp_config.describe` formats these servers into rows.
4. The function iterates through the rows, printing the name, state (enabled/disabled), description, and command using colors from [ai/color.md](/ai/color.md).
5. It prints the list of configuration file paths using `mcp_config.config_paths(directory_manager)`.
6. The process exits successfully.

### Enabling or Disabling an MCP server
1. `mcp_command` is called with `action="enable"` or `action="disable"`, and an argument `mcp_server` (the server name).
2. It calls `mcp_config.set_enabled(args.mcp_server, action == "enable", directory_manager)`.
3. If a `KeyError` occurs (server not found), an error is printed, and the process exits with status 1.
4. If successful, a confirmation message is printed, noting that the change applies to the next agent run, and the process exits successfully.

## Changing it
### Modifying the CLI command structure
1. Modify the `register` function to add new subcommands to the parser.
2. Update the `DEFAULTS` dictionary if new actions or server types are introduced.
3. If the new command requires different arguments, update the `add_command` calls within `register`.

## Contracts & pitfalls
- The `mcp_command` function relies on `ai.tools.mcp_config` to handle all file I/O for `mcp_config.json`.
- If `mcp_config.set_enabled` raises a `KeyError`, the CLI must exit with status 1, and the user is informed to run `ai mcp list`.
- The state change (enable/disable) is not immediate; it only applies to the next agent run.

## Configuration
No configuration.
