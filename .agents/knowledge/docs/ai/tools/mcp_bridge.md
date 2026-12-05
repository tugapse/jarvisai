# MCPBridge (`src/ai/tools/mcp_bridge.py`)

This file manages connections to external MCP servers, wrapping their capabilities into standardized gateway tools that the AI agent can use via a unified interface.

## Look here to
- How to start or stop a specific MCP server connection.
- Where to find the configuration loading mechanism for multiple MCP servers.
- How to check if a specific server gateway requires user approval before execution.
- What the exact structure of the gateway tool signature is for the agent.
- How to handle connection timeouts or execution failures for a server.

## Not here
- The definition of the underlying MCP client session or I/O stream handling ([mcp.client.stdio](/mcp/client/stdio.md)).
- The specific logic for merging multiple configuration files ([ai/tools/mcp_config.py](/ai/tools/mcp_config.md)).
- The definition of the base tool structure ([ai/tools/base.py](/ai/tools/base.md)).

## How it works
### Loading Configurations
1. `load_from_configs(filepaths)` is called, which uses `ai/tools/mcp_config.merge` to combine configurations from multiple files into `self.configured`.
2. `_load_servers(self.configured)` iterates over the merged configurations.
3. For each server, if `enabled` is true, `connect_server` is called. If `auto_allow` is false, the server name is added to `self.approval_required`.

### Connecting a Server
1. `connect_server` calls `_run_async_task` to execute `_async_connect`.
2. `_async_connect` sets up an `asyncio.Event` (`ready`) and creates a background task via `_serve`.
3. `_async_connect` waits on `ready` with a `CONNECT_TIMEOUT` of 120.0s.
4. `_serve` establishes the connection using `stdio_client` and `ClientSession`.
5. Upon successful initialization, `session.list_tools()` is called, populating `self.server_schemas`.
6. `_inject_gateway` is called, which creates and registers the gateway wrapper tool.
7. `ready.set_result(len(tools_response.tools))` signals successful connection back to `_async_connect`.

### Executing a Tool Call
1. The agent calls the gateway wrapper (e.g., `server_name(...)`).
2. The wrapper checks the `action` parameter. If `action` is 'execute', it extracts `command` and `arguments`.
3. If `arguments` is provided as a string, it attempts `json.loads` to convert it to a dictionary.
4. `_execute_mcp_tool` performs universal type casting on the parameters based on the tool's schema.
5. `session.call_tool` is awaited with a `CALL_TIMEOUT` of 300.0s.
6. The result is checked for `is_error`, and the content is processed by `_content_to_text` before returning the final status.

## Changing it
### Modifying the Connection Timeout
1. Change the value of `CONNECT_TIMEOUT` in `MCPBridge`.
2. Update the corresponding timeout logic in `_async_connect` if necessary, though the constant controls the `asyncio.wait_for` call.

### Changing the Default Log Directory Behavior
1. Modify the logic inside `_get_log_dir` to alter the fallback mechanism when `ai.services.directory_manager.DirectoryManager` fails.

### Altering Gateway Tool Behavior
1. Modify the logic inside `_inject_gateway` to change how the `gateway_wrapper` handles specific `action` values or parameter parsing.
2. If changing the signature, ensure the docstring in `_inject_gateway` is updated to reflect the new expected input for the agent.

## Contracts & pitfalls
- The background event loop is managed by a dedicated `threading.Thread` and must be shut down cleanly via `close()` to prevent resource leaks.
- Tool execution relies on the external MCP server responding correctly within `CALL_TIMEOUT` (300.0s).
- The gateway wrapper assumes that if `action` is 'execute', the `command` must exist in `self.server_schemas[server_name]`.
- The `_content_to_text` method summarizes binary payloads (images, audio) into bracketed strings; this summarization logic must be respected if the agent relies on full content.
- `load_from_configs` merges configurations such that later files override earlier ones.

## Configuration
No configuration.
