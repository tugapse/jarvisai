# agent_tools.py (`src/ai/tools/agent_tools.py`)

This file serves as a backwards-compatibility shim, maintaining access to older built-in tools and the `PROJECT_ROOT` variable for legacy code paths.

## Look here to
- How do I access the list of all built-in tools (`AVAILABLE_TOOLS`)?
- Where is the `PROJECT_ROOT` variable being read or set for compatibility?
- Which specific built-in tools are exposed through this shim?
- How is the module structure being patched to support old import patterns?

## Not here
- The implementation details of individual tools like `read_file` or `execute_command` are in their respective modules ([ai/tools/filesystem/tools.md](/ai/tools/filesystem/tools.md), [ai/tools/shell/tools.md](/ai/tools/shell/tools.md)).
- The core logic for tool registration is handled by the ModuleRegistry, which is referenced via [ai/tools/base.md](/ai/tools/base.md).
- The definition of the `tool` decorator is in [ai/tools/base.md](/ai/tools/base.md).

## How it works
### Module Patching
1. The module's class is replaced with `_CompatModule` to intercept attribute access.
2. `_CompatModule` overrides the `PROJECT_ROOT` property to read and write to `_base.PROJECT_ROOT`.
3. `sys.modules[__name__].__class__` is set to `_CompatModule` to activate this behavior for existing code relying on this module.

### Tool Availability Definition
1. `AVAILABLE_TOOLS` is constructed by iterating over a tuple of imported functions (e.g., `read_dir`, `smart_search`).
2. Each function is mapped to its name as a key in the dictionary.

## Changing it
### Adding a new built-in tool to the shim
1. Import the new tool function into `src/ai/tools/agent_tools.py`.
2. Add the new function reference to the tuple defining `AVAILABLE_TOOLS`.
3. Ensure the new tool is correctly registered or accessible via the system if it is intended to be part of the legacy tool set.

## Contracts & pitfalls
- The `_CompatModule` relies on `_base.PROJECT_ROOT` being correctly initialized and managed by `ai/tools/base.py`.
- Changes to the structure of the imported tools (e.g., renaming `read_file`) must be mirrored here if they are to remain accessible via this shim.
- The module patching mechanism (`sys.modules[__name__].__class__ = _CompatModule`) is a low-level runtime modification that should be treated with caution.

## Configuration
No configuration.
