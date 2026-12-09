# Filesystem tools (`ai/tools/filesystem/__init__.py`)

This file registers and exposes the filesystem manipulation tools—listing, reading, writing, patching, and deleting project files—to the system.

## Look here to
- Enable or disable filesystem tools globally via configuration.
- Add a new filesystem operation to the available tools list.
- Change the default ordering or category of filesystem tools.
- Find the concrete implementations for file reading, writing, or deletion.

## Not here
- The specific logic for reading, writing, or deleting files: found in [ai/tools/filesystem/tools.md](/ai/tools/filesystem/tools.md).
- The global tool registration structure: found in [ai/tools/__init__.md](/ai/tools/__init__.md).

## How it works
### Tool Registration
1. The `TOOLS` list is constructed by importing specific functions (`read_dir`, `read_file`, etc.) from `ai.tools.filesystem.tools`.
2. These functions are then exposed via the `TOOLS` variable, which is used by the system to make them available.
3. The `CATEGORY`, `DESCRIPTION`, and `ORDER` variables define how these tools are presented and prioritized.

## Changing it
### Disabling Filesystem Tools
1. Modify the `TOOLS_FILESYSTEM_ENABLED` setting in `config.json` to `false`.
2. This change is read by the system logic that consumes this module's definitions.

### Adding a New Filesystem Tool
1. Implement the new function in [ai/tools/filesystem/tools.md](/ai/tools/filesystem/tools.md).
2. Import the new function into `ai/tools/filesystem/__init__.py`.
3. Add the new function reference to the `TOOLS` list in `ai/tools/filesystem/__init__.py`.

## Contracts & pitfalls
- The tools are enabled by default unless `TOOLS_FILESYSTEM_ENABLED` is explicitly set to `false` in `config.json`.
- The `ORDER` value (10) dictates the execution priority relative to other tool categories.

## Configuration
TOOLS_FILESYSTEM_ENABLED: Controls whether filesystem tools are active; default is true.
