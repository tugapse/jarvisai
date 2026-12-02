## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| MCPAdminTools | /ai/tools/mcp_admin_tools.py |

This component provides administrative tools specifically designed for managing configured Multi-Channel Platform (MCP) servers. Its primary responsibility is to allow the agent to inspect which MCP servers are configured (such as browser or GitHub integrations) and to activate a specific server for the current execution run.

It serves as a specialized service layer within the application architecture, inheriting from [ToolCategory](/ai/tools/category.md). It interacts with the `bridge` object to access configuration data and execute server start commands, providing the interface for the agent to dynamically control its operational environment based on configured tools.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `MCPAdminTools` | Class | Manages the collection of MCP server administration tools. |
| `list_mcp_servers` | Method | Lists all configured MCP servers, detailing their enabled status, running status, and purpose. |
| `enable_mcp_server` | Method | Starts a specified MCP server for the current run, optionally persisting the enabled state for future runs. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `list_mcp_servers` method retrieves server configurations from the bridge and processes them using `mcp_config.describe`. The `enable_mcp_server` method first calls `self.bridge.enable_server(name)` to start the server, and if the operation succeeds and `remember` is true, it attempts to persist the enabled state using `mcp_config.set_enabled`.
- **Side Effects:** Interacts with the external system via `self.bridge.enable_server(name)` which runs a program on the machine. It also reads and writes configuration state via `mcp_config.set_enabled`.
- **Error Handling:** `enable_mcp_server` checks for a missing `name` argument and returns a FAILED status. It also includes a `try...except` block around `mcp_config.set_enabled` to catch exceptions during state saving, noting the failure in the returned result.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai/tools/base.md] (as `tool`), [ai/tools/category.md] (as `ToolCategory`), [ai/tools/mcp_config.md] (as `mcp_config`)
