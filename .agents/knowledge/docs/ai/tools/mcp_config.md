# MCP Server Configuration (`src/ai/tools/mcp_config.py`)

This file manages the loading, merging, and manipulation of configuration for MCP servers, reading from both system-wide and user-specific JSON files.

## Look here to
- How do I load the combined configuration for all MCP servers?
- Where is the user-specific configuration file for MCP servers located?
- How can I programmatically enable or disable a specific MCP server for the current user?
- What is the merge order when combining system and user MCP server definitions?
- How do I generate a list of all servers with their current status (enabled/running)?

## Not here
- The logic for determining the base configuration directory: handled by the directory manager ([ai/services/directory_manager.md](/ai/services/directory_manager.md)).
- The command execution logic for servers: described in the output of `describe`.

## How it works
### Loading all servers
1. `config_paths()` determines the system and user configuration file paths in merge order.
2. `merge()` iterates through these paths:
    a. `_read_servers(path)` reads the JSON file, extracts `mcpServers`, and filters entries to ensure details are dictionaries.
    b. `merge` combines the server dictionaries, where later paths (user file) overwrite earlier ones (system file) key by key.
3. `load_servers()` returns the final merged dictionary.

### Setting server enablement
1. `set_enabled(name, enabled, directory)` first calls `config_paths()` to get system and user paths.
2. It verifies the `name` exists in the merged configuration.
3. It reads the existing user configuration file (`user_path`).
4. It updates the `enabled` status for the specified `name` within the user's `mcpServers` dictionary.
5. It writes the modified data back to the `user_path`.

### Describing server status
1. `describe(servers, running)` takes the server configuration and an optional set of currently running servers.
2. It iterates through sorted server names.
3. For each server, it constructs a row dictionary, calculating `enabled` via `is_enabled()`, `running` by checking membership in the `running` set, and formatting the `command` from `command` and `args`.

## Changing it
### Modifying the server merge logic
1. Modify `merge()` to change the merging strategy (e.g., deep merge instead of shallow overwrite).
2. Update `_read_servers()` if the expected structure of `mcpServers` changes.
3. Test with both system and user configuration files to ensure the new merge logic behaves as expected.

### Changing the default enablement behavior
1. Modify `is_enabled()` to change the default assumption (currently `True` if `enabled` key is missing).
2. Update documentation or tests to reflect the new default state.

## Contracts & pitfalls
- The `merge` function assumes that if a server name exists in both system and user files, the user's definition takes precedence for any overlapping keys.
- `set_enabled` relies on `config_paths` correctly identifying the user configuration directory; failure to find the server name raises `KeyError`.
- The `describe` function assumes that if `command` or `args` are present, they can be safely converted to strings and joined for the `command` field.
- Shipped servers start disabled unless explicitly enabled via `ai mcp enable NAME` or the agent tool.

## Configuration
No configuration.
