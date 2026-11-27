## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **mcp.py** | [cli/mcp.py](/cli/mcp.py) |

This component provides the command-line interface (CLI) interface for managing Machine Control Protocol (MCP) servers. Its primary responsibility is to allow users to view, enable, or disable specific external tools (like browser automation or GitHub integration) that agents can utilize during execution. It manages the persistence of these settings in a configuration file.

Architecturally, this module acts as a controller layer for the `ai` CLI. It interfaces with configuration management via `ai.tools.mcp_config` to read and write user preferences, and it uses `ai.cli.base` utilities to structure and execute subcommands (`list`, `enable`, `disable`).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the `mcp` command structure with the main command parser, setting up subcommands for listing, enabling, and disabling MCP servers. |
| `add_legacy` | Function | A placeholder function intended for adding legacy command support to the parser. |
| `mcp_command` | Function | The main handler function executed when an `ai mcp` command is invoked. It interprets the action (`list`, `enable`, `disable`) and calls the appropriate configuration logic. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `mcp_command` function determines the requested action from the parsed arguments. If the action is "list", it retrieves and formats server information from `mcp_config`. If the action is "enable" or "disable", it calls `mcp_config.set_enabled` to persist the state change.
- **Side Effects:** The code reads and writes to the filesystem via `ai.tools.mcp_config` to manage `mcp_config.json`. It also interacts with standard output/error streams (`func.out`, `func.error`) and calls `sys.exit()` upon completion or failure.
- **Error Handling:** It catches `KeyError` during configuration updates if the specified `mcp_server` name does not exist, reporting an error via `func.error` and exiting with status 1.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `sys`
- **Internal:** [ai.cli.base](/ai/cli/base.md), [ai.functions](/ai/functions.md), [ai.color](/ai/color.md), [ai.tools.mcp_config](/ai/tools/mcp_config.md)