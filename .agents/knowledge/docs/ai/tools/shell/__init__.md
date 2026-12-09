# Shell tool (`ai/tools/shell/__init__.py`)

This file registers the `execute_command` function as a shell tool available to the AI system.

## Look here to
- How do I enable or disable the shell tool globally?
- Where is the definition for the shell command execution logic?
- How is the shell tool categorized and ordered relative to other tools?

## Not here
- The actual implementation of running the shell command: found in [ai/tools/shell/tools.md](/ai/tools/shell/tools.md).
- The overall system configuration structure: referenced in [ai/__init__.md](/ai/__init__.md).

## How it works
1. The module defines `CATEGORY` ("shell"), `DESCRIPTION`, and `ORDER` (30) for tool registration.
2. It imports `execute_command` from `ai.tools.shell.tools`.
3. It exposes the tool by populating the `TOOLS` list with `execute_command`.

### Tool Registration
The tool is registered by placing `execute_command` into the `TOOLS` list, which is then consumed by the system's tool discovery mechanism.

## Changing it
### Modifying Tool Visibility
1. Change the value of `TOOLS_SHELL_ENABLED` in `config.json` to control if the tool is available.
2. If disabling, ensure the configuration system respects the `TOOLS_SHELL_ENABLED` flag.

### Changing Tool Order
1. Modify the `ORDER` variable to change when the shell tool is considered during tool selection.

## Contracts & pitfalls
- The tool is disabled by default if `TOOLS_SHELL_ENABLED` is set to `false` in `config.json`.
- The tool relies on `execute_command` from [ai/tools/shell/tools.md](/ai/tools/shell/tools.md) for execution logic.

## Configuration
TOOLS_SHELL_ENABLED: Controls whether the shell tool is active. Default is true (implied by the docstring).
