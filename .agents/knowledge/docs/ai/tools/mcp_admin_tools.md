# MCPAdminTools (`src/ai/tools/mcp_admin_tools.py`)

This file provides administrative tools for managing configured Multi-Channel Platform (MCP) servers, allowing users to list available servers and explicitly enable them for the current run.

## Look here to
- How do I list all configured MCP servers and their current status?
- How do I enable a specific MCP server (like 'playwright') for the current execution?
- Where is the logic for persisting an enabled server setting across runs?
- What is the process for starting a server, considering the user approval gate?

## Not here
- The definition of the `tool` decorator: see [ai/tools/base.md](/ai/tools/base.md).
- The structure of the `ToolCategory` base class: see [ai/tools/category.md](/ai/tools/category.md).
- The underlying configuration persistence logic: see [ai/tools/mcp_config.md](/ai/tools/mcp_config.md).

## How it works
### Listing MCP Servers
1. `list_mcp_servers` is called.
2. It retrieves the set of currently running servers from `self.bridge.server_schemas`.
3. It calls `mcp_config.describe` using the configured servers from `self.bridge.configured` and the running set.
4. It returns a dictionary containing the list of servers.

### Enabling an MCP Server
1. `enable_mcp_server` is called with a `name` argument.
2. It validates that `name` is present.
3. It calls `self.bridge.enable_server(name)` to start the server.
4. It checks the `remember` argument (defaults to false).
5. If the server started successfully AND `remember` is true, it attempts to call `mcp_config.set_enabled(name, True)` to save the setting, handling potential exceptions.
6. It returns the result of the enabling process.

## Changing it
### Modifying the Server Listing Output
1. Update the logic within `list_mcp_servers` to alter the data structure returned in the `servers` list.
2. Ensure the structure matches what downstream consumers expect, as defined by the return type of `list_mcp_servers`.

### Changing Server Persistence Logic
1. Modify the conditional logic inside `enable_mcp_server` that checks if `remember` is true.
2. If changing persistence, ensure the exception handling block around `mcp_config.set_enabled` is updated to reflect new failure modes.

## Contracts & pitfalls
- `enable_mcp_server` requires a non-empty `name` argument derived from `list_mcp_servers`.
- Starting a server via `enable_mcp_server` is gated by `AgentOrchestrator._gatekeeper` before execution.
- If `remember` is true, the function relies on `mcp_config.set_enabled` succeeding to persist the state; failure here results in a "note" being added to the result.
- The `list_mcp_servers` relies on `self.bridge.server_schemas` being populated correctly to determine which servers are currently running.

## Configuration
No configuration.
