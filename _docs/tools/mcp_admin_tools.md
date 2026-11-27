## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **MCPAdminTools** | [tools/mcp_admin_tools.py](/tools/mcp_admin_tools.py) |

This component provides a set of administrative tools specifically designed to manage and inspect configured Multi-Cloud Platform (MCP) servers. Its primary responsibility is to allow users to view which MCP servers are available and to explicitly enable a selected server for the current execution context.

This class acts as a specialized service layer within the application's toolset. It inherits from [ToolCategory](/ai/tools/category.md) and utilizes the `bridge` object to interact with the underlying configuration and execution environment, coordinating with the `ai.tools.mcp_config` module for persistence.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MCPAdminTools` | Class | Manages MCP server operations. Inherits from [ToolCategory](/ai/tools/category.md). |
| `list_mcp_servers` | Method | Lists all configured MCP servers, detailing their enabled status, running status, and purpose. Returns a dictionary containing a list of server details. |
| `enable_mcp_server` | Method | Starts a specified MCP server for the current run, requiring user approval. Optionally persists the enabled state for future runs. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `list_mcp_servers` queries the bridge for currently running servers and uses `mcp_config.describe` to fetch and structure the server metadata from the configured state. `enable_mcp_server` first calls `self.bridge.enable_server(name)` to start the process, and if the operation succeeds and `remember` is true, it attempts to persist the change using `mcp_config.set_enabled(name, True)`.
- **Side Effects:** Spawns processes (via `self.bridge.enable_server`), reads configuration state from the bridge, and writes configuration state to the filesystem (via `mcp_config.set_enabled`).
- **Error Handling:** `enable_mcp_server` checks if the `name` argument is provided. It catches generic `Exception` during the attempt to save the configuration state after a successful start.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai.tools.base.tool](/ai/tools/base.md), [ai.tools.category.ToolCategory](/ai/tools/category.md), `ai.tools.mcp_config`