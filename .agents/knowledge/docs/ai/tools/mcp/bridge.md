# MCPBridge (`src/ai/tools/mcp/bridge.py`)

This file manages asynchronous connections to external MCP servers, wrapping their available tools into a unified Gateway interface for the AI agent.

## Look here to
- How do I enable a specific MCP server defined in a configuration file?
- Where is the logic to handle user approval for servers set to `auto_allow: false`?
- How can I change the connection timeout settings for MCP servers?
- What is the flow for executing a tool command after listing available tools?
- How are the raw tool schemas converted into a readable format for the agent?

## Not here
- The definition of the underlying `ClientSession` or `StdioServerParameters` is in `mcp`.
- The logic for merging multiple configuration files is in `ai/tools/mcp/config.md`.
- The definition of the base `tool` wrapper is in `ai/tools/base.md`.

## How it works
### Loading Servers from Configs
1. `load_from_configs(filepaths)` calls `merge` from `ai/tools/mcp/config.py` to create `self.configured`.
2. `_load_servers(self.configured)` iterates over configured servers.
3. If a server is enabled, `connect_server` is called, which uses `_run_async_task` to execute `_async_connect`.
4. `_async_connect` starts the `_serve` task and waits on a `ready` future for `CONNECT_TIMEOUT`.
5. `_serve` establishes the `ClientSession`, fetches tools, populates `self.server_schemas`, and calls `_inject_gateway`.

### Executing a Tool Command
1. The agent calls the gateway wrapper, which routes based on `action`.
2. If `action` is 'execute', `_execute_mcp_tool` is called.
3. `_execute_mcp_tool` performs universal type casting on `raw_params` against the tool's schema.
4. It calls `session.call_tool(command, arguments=casted_params)` wrapped in `asyncio.wait_for` with `CALL_TIMEOUT`.
5. The result is processed, checking for `is_error`, and returned as a status dictionary.

## Changing it
### Modifying Tool Execution Timeout
1. Change the value of `MCPBridge.CALL_TIMEOUT` in `src/ai/tools/mcp/bridge.py`.
2. If the timeout needs to be configurable per server, modify `_async_connect` to accept a timeout parameter and update `_execute_mcp_tool` accordingly.

### Altering Server Connection Logic
1. Modify `_async_connect` to change how `server_env` is constructed when merging `os.environ` with provided `env`.
2. If the connection mechanism needs to change from `stdio_client` to another method, update the `AsyncExitStack` context in `_serve`.

## Contracts & pitfalls
- The gateway wrapper's docstring dictates the interface for the agent; changes here affect agent behavior.
- `_execute_mcp_tool` relies on the input schema (`input_schema` or `inputSchema`) being present and correctly structured for type casting to succeed.
- The background loop runs in a dedicated thread managed by `self._thread`; ensure `close()` is called to join this thread cleanly.
- `_format_tools_list` assumes tool schemas contain `properties` or `inputSchema` to correctly describe arguments.

## Configuration
No configuration.
