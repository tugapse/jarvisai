## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **mcp_config.py** | [tools/mcp_config.py](/tools/mcp_config.py) |

This component is responsible for managing the configuration of MCP (Multi-Channel Protocol) servers. It handles the merging of system-wide default server configurations (from `system/config/mcp_config.json`) with user-specific overrides (from `user/config/mcp_config.json`). The core functionality ensures that user settings take precedence over system defaults, allowing users to enable or disable specific servers.

Architecturally, this module acts as a configuration service layer. It provides functions to load, describe, and modify the active server configurations, integrating the system's baseline settings with the user's personalized state, which is crucial for the operational control of the agent's tools.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `config_paths(directory=None)` | Function | Returns a list of file paths in merge order: [system file, user file]. |
| `_read_servers(path: str)` | Function | Reads a JSON configuration file at the given path and extracts the `mcpServers` dictionary. |
| `merge(paths: List[str], on_error=None)` | Function | Merges server configurations from a list of paths, where later paths overwrite earlier ones. |
| `load_servers(directory=None)` | Function | Loads and merges all server configurations from the system and user files. |
| `is_enabled(details: Dict[str, Any])` | Function | Checks if a server configuration detail indicates it is enabled (defaults to True if missing). |
| `describe(servers: Dict[str, Dict[str, Any]], running: Optional[set] = None)` | Function | Generates a list of structured dictionaries, one for each server, detailing its status (enabled, running, etc.). |
| `set_enabled(name: str, enabled: bool, directory=None)` | Function | Modifies the user configuration file to explicitly enable or disable a server by name, returning the path to the modified file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** Configuration loading involves reading two files (system and user) and merging their `mcpServers` dictionaries. The merge operation uses dictionary unpacking (`{**merged.get(name, {}), **details}`) to ensure that details from later files overwrite earlier ones for the same server name. Server status is determined by checking the `enabled` key, defaulting to `True`.
- **Side Effects:** The code explicitly reads from and writes to the filesystem via `os.path.exists`, `open`, and `json.load`/`json.dump`. The `set_enabled` function modifies the user configuration file.
- **Error Handling:** The `merge` function includes an optional `on_error` callback to handle exceptions during file reading, allowing the process to continue with other files if one fails. `set_enabled` raises a `KeyError` if the specified server name is not found in either the system or user configuration.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `typing`
- **Internal:** [ai.services.directory_manager](/ai/services/directory_manager.md)