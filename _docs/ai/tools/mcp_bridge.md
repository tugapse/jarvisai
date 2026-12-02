## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **MCPBridge** | [ai/tools/mcp_bridge.py](/ai/tools/mcp_bridge.py) |

This component is responsible for establishing and managing persistent, asynchronous connections to external Multi-Client Protocol (MCP) servers. Its primary function is to act as a standardized gateway, abstracting the complex, stream-based communication with various backend systems into a unified interface consumable by the AI agent. It handles the lifecycle management of these connections, including initialization, tool discovery, and execution of remote commands.

The `MCPBridge` serves as a core service layer within the application architecture. It interfaces with configuration loading via [ai/tools/mcp_config.md] and registers its capabilities using [ai/tools/category.md] and [ai/tools/base.md]. It utilizes background threads and asyncio to maintain concurrent, non-blocking connections to multiple external servers, allowing the main application flow to remain responsive while backend operations proceed.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MCPServerCategory` | Class | Represents a single MCP server as a tool category, providing methods to describe its available tools. |
| `MCPBridge` | Class | Manages all connections, tool registration, and lifecycle of MCP servers. |
| `MCPServerCategory.category_name` | Static Method | Generates a sanitized, constrained name suitable for tool categorization from a server name string. |
| `MCPServerCategory.get_category_tools` | Method | Returns the list of gateway tools associated with this server category. |
| `MCPServerCategory.describe_open` | Method | Returns a formatted string describing the tools available on the server via the bridge. |
| `MCPBridge.load_from_configs` | Method | Loads and merges server configurations from a list of specified file paths, initiating server loading. |
| `MCPBridge.load_from_config` | Method | Loads server connection details from a single JSON configuration file and initiates connections. |
| `MCPBridge.enable_server` | Method | Explicitly starts a previously configured but disabled server, making its gateway tool immediately available. |
| `MCPBridge.requires_approval` | Method | Checks if a given tool name belongs to a server that requires explicit user approval before execution. |
| `MCPBridge.connect_server` | Method | Initiates the connection process for a specific MCP server using provided command and arguments. |
| `MCPBridge.close` | Method | Gracefully shuts down all active server connections, terminates background tasks, and unregisters tools. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The bridge operates by spawning a dedicated background thread running an asyncio event loop. For each configured server, it initiates an asynchronous connection using `stdio_client`. Upon successful connection, it fetches the server's tool schemas, registers a unified `gateway_wrapper` tool for the AI agent, and then enters a waiting state until the server's stop event is signaled. The `gateway_wrapper` routes incoming agent requests based on an 'action' parameter ('list_tools' or 'execute').
- **Side Effects:** The code explicitly interacts with the filesystem (reading configuration files, writing server stderr logs via `_open_errlog`), spawns background threads (`_start_background_loop`), and manages external process execution via standard I/O streams (`stdio_client`).
- **Error Handling:** It uses `asyncio.wait_for` with defined timeouts (`CONNECT_TIMEOUT`, `CALL_TIMEOUT`) to prevent indefinite blocking. Errors during connection or execution are caught, logged using `ai/functions.md`, and returned to the caller as a structured failure dictionary.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `asyncio`, `threading`, `json`, `os`, `contextlib`, `re`, `typing`.
- **Internal:** [ai/functions.md], [ai/tools/base.md], [ai/tools/category.md], [ai/tools/mcp_config.md], [ai/services/directory_manager.md], `mcp.ClientSession`, `mcp.StdioServerParameters`, `mcp.client.stdio`.
