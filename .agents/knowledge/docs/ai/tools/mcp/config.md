# MCP Server Configuration (`src/ai/tools/mcp/config.py`)

This file manages the loading, merging, and modification of configuration settings for MCP servers, reading from both system-wide and user-specific JSON files.

## Look here to
- How do I load the combined configuration for all MCP servers?
- Where is the user-specific configuration file for MCP servers located?
- How can I programmatically enable or disable a specific MCP server for the current user?
- What is the merge order when combining system and user MCP server definitions?
- How do I generate the list of servers with their current running status?

## Not here
- The definition of the `DirectoryManager` class: see [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The core logic for running or managing the MCP servers themselves.

## How it works
### Loading all servers
1. `config_paths()` determines the system and user configuration file paths in merge order.
2. `merge()` iterates through these paths, calling `_read_servers()` for each.
3. `_read_servers(path)` reads the JSON file, extracts the `mcpServers` dictionary, and returns it.
4. `merge()` combines server definitions, where later paths (user config) overwrite earlier ones (system config) key by key.
5. `load_servers()` returns the final merged dictionary of servers.

### Setting server enablement
1. `set_enabled(name, enabled)` first calls `config_paths()` to get system and user paths.
2. It verifies the `name` exists in the merged configuration using `merge([system_path, user_path])`.
3. It reads the existing user configuration file (or initializes an empty one).
4. It updates the `enabled` flag for the specified `name` within the user's `mcpServers`.
5. It writes the modified data back to the user configuration file at `user_path`.

## Changing it
### Modifying the configuration merge logic
1. Change the logic inside `merge()` to alter how conflicts are resolved between system and user definitions.
2. If changing the merge order, update the sequence returned by `config_paths()` to reflect the new precedence.
3. Ensure that `_read_servers` correctly handles empty or malformed JSON files if the error handling in `merge` needs adjustment.

### Changing the default enablement behavior
1. Modify the logic within `is_enabled(details)` to change the default assumption if the "enabled" key is missing in a server's details.
2. If changing the default, ensure `describe()` reflects this change in its output structure.

## Contracts & pitfalls
- The system relies on `DirectoryManager` to correctly provide the system and user configuration directories via `directory.get_system_config_dir()` and `directory.get_user_config_directory()`.
- `set_enabled` requires the server `name` to exist in the merged configuration derived from both system and user files, otherwise it raises `KeyError`.
- The merge operation uses dictionary unpacking (`{**merged.get(name, {}), **details}`), meaning the details from the *later* path in `config_paths` will overwrite conflicting keys from the *earlier* path.
- `is_enabled` defaults to `True` unless the "enabled" key is explicitly set to `False`.

## Configuration
No configuration.
