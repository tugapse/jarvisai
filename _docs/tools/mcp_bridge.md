## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **MCPBridge** | [tools/mcp_bridge.py](/tools/mcp_bridge.py) |

This component is responsible for establishing and managing connections to external Multi-Client Protocol (MCP) servers. Its primary function is to act as a bridge, abstracting the complex, asynchronous, standard I/O communication with various backend services into a unified, simple interface consumable by the AI agent (JARVIS). It handles the lifecycle of these connections, including startup, tool discovery, and execution.

The `MCPBridge` serves as a critical service layer within the application architecture. It orchestrates the loading of server configurations, spawns background threads and asyncio loops to maintain persistent connections, and registers gateway tools via the [ToolRegistry](/ai/tools/base.md) interface. The `MCPServerCategory` class further organizes these gateways into logical categories for the agent.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MCPServerCategory` | Class | Represents a single MCP server as a tool category, managing its gateway tool and description. |
| `MCPBridge` | Class | Manages all connections, tool registration, and lifecycle of MCP servers. |
| `MCPServerCategory.category_name` | Static Method | Converts a server name into a standardized, safe, and truncated name suitable for tool registration. |
| `MCPServerCategory.get_category_tools` | Method | Returns the list of gateway tools associated with this server category. |
| `MCPServerCategory.describe_open` | Method | Returns the formatted list of tools available for the server when the category is opened. |
| `MCPBridge.load_from_configs` | Method | Loads and merges server configurations from a list of JSON file paths, initiating server loading. |
| `MCPBridge.enable_server` | Method | Explicitly starts a previously configured but disabled server, making its gateway tool available. |
| `MCPBridge.load_from_config` | Method | Loads server connection details from a single JSON configuration file and initiates connections. |
| `MCPBridge.requires_approval` | Method | Checks if a given tool name belongs to a server that requires explicit user approval before execution. |
| `MCPBridge.connect_server` | Method | Initiates the connection process for a specific MCP server using its defined command and arguments. |
| `MCPBridge.close` | Method | Gracefully shuts down all active server connections, terminates background tasks, and unregisters tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The bridge operates by maintaining a dedicated background `asyncio` event loop running in a separate `threading.Thread`. For each configured server, it spawns a persistent `_serve` task. This task uses `stdio_client` to manage the bidirectional I/O stream with the external process. Upon successful connection, it calls `session.list_tools()` to discover available commands, stores these schemas in `self.server_schemas`, and then uses `_inject_gateway` to create a single, unified wrapper function for the agent. The `gateway_wrapper` routes calls based on the `action` parameter ('list_tools' or 'execute'), performing necessary type casting and asynchronous execution via `session.call_tool()`.
- **Side Effects:** The code heavily interacts with the filesystem (reading configuration files, writing server stderr logs via `_open_errlog`), spawns external processes (via `stdio_client`), and manages complex concurrency using `asyncio.Task` and `threading.Thread`.
- **Error Handling:** Connection failures, timeouts (`CONNECT_TIMEOUT`, `CALL_TIMEOUT`), and JSON parsing errors are caught. Failures during execution result in a dictionary response containing a `"FAILED"` status and an error message. The `_serve` method uses `AsyncExitStack` to ensure resources (like file handles) are cleaned up even upon exceptions.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `log_dir` — Optional directory path where per-server stderr logs will be stored. If unset, it attempts to use a system-defined directory via `ai.services.directory_manager`.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `threading`, `json`, `os`, `re`, `contextlib`.
- **Internal:** [mcp.ClientSession](/mcp/client_session.py), [mcp.StdioServerParameters](/mcp/stdio_server_parameters.py), [ai.functions](/ai/functions.py), [ai.tools.base](/ai/tools/base.py), [ai.tools.category](/ai/tools/category.py).