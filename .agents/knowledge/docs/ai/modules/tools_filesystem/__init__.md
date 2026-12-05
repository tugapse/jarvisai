# Filesystem tools (`src/ai/modules/tools_filesystem/__init__.py`)

This file registers and exposes the filesystem manipulation tools (list, read, write, patch, delete) as a module to the AI system.

## Look here to
- Enable or disable the filesystem tools module globally.
- Change the description or category of the filesystem tools module.
- Access the list of available filesystem functions for tool registration.

## Not here
- The implementation details of `read_dir`, `read_file`, `write_file`, etc., are in [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md).
- How the `ToolModule` is initialized or used is detailed in [ai/modules/base_module.md](/ai/modules/base_module.md).

## How it works
### Module Creation
1. The `create_module` function is called to instantiate a `ToolModule`.
2. It passes the module name ("tools_filesystem"), the list of available tools (`TOOLS`), and metadata (category="filesystem", description="List folders and read, write, patch or delete project files.") to the `ToolModule` constructor.
3. The resulting `ToolModule` instance is returned.

## Changing it
### Disabling Filesystem Tools
1. Modify the configuration to set "TOOLS_FILESYSTEM_ENABLED" to false.
2. This prevents the module from being loaded by the system.

## Contracts & pitfalls
- The module is enabled by default unless "TOOLS_FILESYSTEM_ENABLED" is set to false in config.json.
- The `TOOLS` list relies on the functions being correctly exported from [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md).

## Configuration
TOOLS_FILESYSTEM_ENABLED: Controls whether the filesystem tools module is active. Default is true.
