# Shell tool: run non-interactive commands in the project. (`ai/modules/tools_shell/__init__.py`)

This file registers the `execute_command` function as a shell tool module, making it available to the system.

## Look here to
- How do I enable or disable the shell tool functionality?
- Where is the list of available shell commands defined for the system?
- How do I modify the description or category of the shell tool module?
- How is the `execute_command` function exposed as a tool?

## Not here
- The implementation details of running a command: found in [ai/modules/tools_shell/tools.md](/ai/modules/tools_shell/tools.md).
- The base structure for all modules: found in [ai/modules/base_module.md](/ai/modules/base_module.md).
- The top-level module registration: found in [ai/__init__.md](/ai/__init__.md).

## How it works
### Module Initialization
1. The `create_module()` function is called to instantiate a `ToolModule`.
2. This module is initialized with the name "tools_shell", the list of tools `TOOLS` (which contains `execute_command`), and the category "shell".
3. The resulting `ToolModule` instance is returned.

## Changing it
### Changing the tool description or category
1. Modify the string arguments passed to `ToolModule` within `create_module()`.
2. Ensure the new description accurately reflects the tool's purpose.

### Disabling the shell tool
1. Set the `TOOLS_SHELL_ENABLED` configuration key to `false` in `config.json`.

## Contracts & pitfalls
- The tool is enabled by default unless `TOOLS_SHELL_ENABLED` is explicitly set to `false` in `config.json`.
- The tool relies on `execute_command` from [ai/modules/tools_shell/tools.md](/ai/modules/tools_shell/tools.md) for execution logic.

## Configuration
TOOLS_SHELL_ENABLED: Controls whether the shell tool is active. Default is true.
