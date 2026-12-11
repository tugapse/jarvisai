# MCPAdminTools (`src/ai/tools/mcp/admin.py`)

This file provides tools for viewing and enabling configured Multi-Channel Protocol (MCP) servers, such as browser or GitHub integrations.

## Look here to
- How do I list all configured MCP servers and their current status?
- How do I start a specific MCP server for the current run?
- Where is the logic to persist the 'enabled' state of an MCP server across runs?
- What is the process for enabling a server that requires user approval?

## Not here
- The definition of the base `tool` decorator: see [ai/tools/base.md](/ai/tools/base.md).
- The definition of `ToolCategory`: see [ai/tools/category.md](/ai/tools/category.md).
- The mechanism for saving configuration settings: see [ai/tools/mcp/config.md](/ai/tools/mcp/config.md).

## How it works
### Listing MCP Servers
1. `list_mcp_servers` retrieves the set of currently running servers from `self.bridge.server_schemas`.
2. It calls `mcp_config.describe` using the configured servers from `self.bridge.configured` and the running set.
3. It returns a dictionary containing the list of servers under the "servers" key.

### Enabling an MCP Server
1. `enable_mcp_server` extracts the server `name` from `kwargs`. If missing, it returns a FAILED status.
2. It calls `self.bridge.enable_server(name)` to start the server, which is gated by `AgentOrchestrator._gatekeeper`.
3. It checks the `remember` flag from `kwargs`. If the server started successfully AND `remember` is true, it attempts to save the enabled state using `mcp_config.set_enabled(name, True)`.
4. It returns the result from `self.bridge.enable_server` potentially augmented with a "saved_to" note or an error note.

## Changing it
### Modifying server listing behavior
1. Update the logic within `list_mcp_servers` to change how `running` is determined from `self.bridge.server_schemas`.
2. Ensure the structure returned by `mcp_config.describe` remains compatible with the expected `{"status": "SUCCESS", "servers": rows}` format.

### Changing server enabling logic
1. Modify `enable_mcp_server` to change how the `remember` boolean is parsed from `kwargs`.
2. If changing the persistence logic, ensure the `try...except` block around `mcp_config.set_enabled` handles the new exception types correctly.

## Contracts & pitfalls
- `enable_mcp_server` relies on `self.bridge.enable_server(name)` successfully executing the server start, which is subject to external gating.
- If `remember` is true, the code assumes `mcp_config.set_enabled` will succeed or that the resulting exception is acceptable as a "note" in the return dictionary.
- The input `name` to `enable_mcp_server` must match a name present in the configuration read by `list_mcp_servers`.

## Configuration
No configuration.
