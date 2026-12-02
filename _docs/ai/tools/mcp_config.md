## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **mcp_config** | [ai/tools/mcp_config.py](/ai/tools/mcp_config.py) |

This component is responsible for managing the configuration of MCP (Multi-Channel Protocol) servers. It handles the merging of system-wide default server configurations (from a shipped file) with user-specific overrides (from a user configuration file). The primary responsibility is to provide a unified, authoritative view of which servers are defined and how they are configured.

This module acts as a configuration service within the application architecture. It relies on the [ai/services/directory_manager.md](/ai/services/directory_manager.md) to locate the correct system and user configuration directories. It provides functions to load the merged configuration, check server enablement status, and modify the user-specific enablement settings.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `config_paths(directory=None)` | Function | Returns a list of paths in merge order: [system file, user file]. If no directory is provided, it uses the [ai/services/directory_manager.md](/ai/services/directory_manager.md) to resolve paths. |
| `_read_servers(path: str)` | Function | Reads a JSON configuration file at the given path and extracts the `mcpServers` dictionary, returning only valid server entries. (Internal helper). |
| `merge(paths: List[str], on_error=None)` | Function | Merges server configurations from a list of paths. Later files overwrite earlier ones for the same server key. |
| `load_servers(directory=None)` | Function | Loads and merges all MCP server configurations from the system and user paths. |
| `is_enabled(details: Dict[str, Any])` | Function | Checks if a server configuration detail dictionary indicates the server is enabled, defaulting to `True` if the key is missing. |
| `describe(servers: Dict[str, Dict[str, Any]], running: Optional[set] = None)` | Function | Generates a list of descriptive rows for all configured servers, including their enabled status, running status, and command string. |
| `set_enabled(name: str, enabled: bool, directory=None)` | Function | Modifies the user's configuration file to explicitly enable or disable a named server. Raises `KeyError` if the server name is not found in any configuration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `merge` function iterates through provided configuration paths, reading server definitions from each. It uses dictionary unpacking (`{**merged.get(name, {}), **details}`) to ensure that details from later files successfully overwrite or augment details from earlier files for the same server name.
- **Side Effects:** The `set_enabled` function writes to the user's configuration file, which involves reading the existing JSON, modifying the `mcpServers` structure, and writing the updated JSON back to disk.
- **Error Handling:** The `merge` function includes an optional `on_error` callback to handle exceptions during file reading for any given path, allowing the merge process to continue despite a single file error. `set_enabled` explicitly raises a `KeyError` if the server name is not present in the combined system/user configuration.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `typing`
- **Internal:** [ai/services/directory_manager.md](/ai/services/directory_manager.md)
