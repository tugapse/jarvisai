# agent_tools.py (`src/ai/tools/agent_tools.py`)

This file acts as a backwards-compatibility shim, preserving old import paths for built-in tools that have been moved to specific application modules.

## Look here to
- Find the list of all currently available built-in tools (`AVAILABLE_TOOLS`).
- Understand how old code relying on `PROJECT_ROOT` access is maintained.
- Determine which specific tools are exposed via this shim (e.g., `read_file`, `execute_command`).
- See which underlying modules provide the actual tool implementations.

## Not here
- The implementation details of individual tools (e.g., how `web_search` queries the web) are in their respective modules ([ai/modules/tools_web/tools.md](/ai/modules/tools_web/tools.md)).
- The core logic for tool registration is in the base tools module ([ai/tools/base.md](/ai/tools/base.md)).
- The definition of `PROJECT_ROOT` itself is in the base tools module ([ai/tools/base.md](/ai/tools/base.md)).

## How it works
### Module Replacement Flow
1. The module imports necessary functions from specific tool modules (e.g., `read_dir` from [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md)).
2. It compiles a dictionary `AVAILABLE_TOOLS` mapping tool names to their imported functions.
3. It defines `_CompatModule` which overrides `PROJECT_ROOT` access to proxy calls to `_base.PROJECT_ROOT`.
4. Finally, `sys.modules[__name__].__class__` is set to `_CompatModule`, forcing all imports of this file to use the compatibility layer.

### Project Root Forwarding Flow
1. When code accesses `PROJECT_ROOT` through this shim, the `_CompatModule.PROJECT_ROOT` property is invoked.
2. This property returns the value stored in `_base.PROJECT_ROOT`.
3. If a setter is called, it updates `_base.PROJECT_ROOT` directly.

## Changing it
### Adding a new backwards-compatible tool
1. Import the new tool function from its correct module (e.g., `from ai.modules.tools_new.tools import new_tool`).
2. Add the new function to the tuple used to build `AVAILABLE_TOOLS`.
3. Ensure the new tool is correctly registered or available in the system if it needs to be discoverable by the ModuleRegistry.

### Modifying Project Root behavior
1. Change the logic within the `_CompatModule.PROJECT_ROOT` property or setter.
2. If the change affects how other tools rely on the root path, review the contracts in [ai/tools/base.md](/ai/tools/base.md).

## Contracts & pitfalls
- The file exists purely to maintain compatibility with old import patterns; its primary function is proxying.
- Any change to the underlying tool functions in modules like [ai/modules/tools_filesystem/tools.md](/ai/modules/tools_filesystem/tools.md) must be tested against the expected interface used by the tools listed in `AVAILABLE_TOOLS`.
- The `PROJECT_ROOT` setter relies entirely on the implementation of `_base.PROJECT_ROOT` in [ai/tools/base.md](/ai/tools/base.md).

## Configuration
No configuration.
