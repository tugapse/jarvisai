## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **mcp.py** | [ai/cli/mcp.py](/ai/cli/mcp.py) |

This component provides the command-line interface (CLI) entry point for managing Modular Component Providers (MCP) servers. Its primary responsibility is to allow users to list, enable, or disable specific external tools (like browser automation or GitHub integrations) that agents can utilize. It manages the persistence of these settings by reading and writing to a configuration file.

This module acts as a CLI controller, interfacing with the configuration management logic found in [ai/tools/mcp_config.md]. It uses the command structure defined in [ai/cli/base.md] to parse user arguments and then calls functions from [ai/functions.md] and utilizes color formatting from [ai/color.md] to present the status of the MCP servers to the user.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register(subparsers, parent)` | Function | Registers the `mcp` command group with the provided argument parser structure. |
| `add_legacy(parser)` | Function | Placeholder function for adding legacy MCP commands. |
| `mcp_command(prog, args, directory_manager)` | Function | Main handler for `ai mcp list`, `ai mcp enable`, and `ai mcp disable` commands, managing configuration persistence. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `mcp_command` function determines the required action (`list`, `enable`, or `disable`) from the parsed arguments. If listing, it calls `mcp_config.describe` on loaded servers. If enabling or disabling, it calls `mcp_config.set_enabled` to persist the change in the configuration file.
- **Side Effects:** Reads and writes to the user's configuration file (`mcp_config.json`) via `ai/tools/mcp_config.md`. It also calls `sys.exit()` to terminate the program after execution.
- **Error Handling:** Catches `KeyError` during the enabling/disabling process if the specified server name does not exist, printing an error message via `func.error` and exiting with status 1.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `sys`
- **Internal:** [ai/cli/base.md], [ai/functions.md], [ai/color.md], [ai/tools/mcp_config.md]
