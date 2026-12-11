# BaseModule (`src/ai/modules/base_module.py`)

This file defines the foundational classes (`BaseModule`, `ModuleTools`, `ToolModule`) that enforce a consistent lifecycle and structure for all pluggable components within the system.

## Look here to
- How do I register custom tools within a module?
- What is the correct sequence for initializing and shutting down a module?
- How can I create a module that specifically exposes a set of agent tools?
- Where is the state managed when accessing a module instance before initialization?

## Not here
- The specific implementation logic for a module's engine: this is deferred to subclasses of `BaseModule`.
- The configuration mechanism for enabling/disabling modules: this is controlled via `config.json` (implied by `ToolModule` documentation).
- The definition of tool categories: this is handled by `ai/tools/category.py` ([ai/tools/category.md]).

## How it works
### Module Initialization Flow
1. A module instance is created, setting `_is_initialized` to `False`.
2. `initialize()` is called: If `_is_initialized` is `True`, it logs a warning and exits. Otherwise, it logs initialization and sets `_is_initialized = True`.
3. `get_instance()` is called: If `_is_initialized` is `False`, it calls `initialize()` internally before returning `self._instance`.
4. `shutdown()` is called: It resets `self._instance` to `None` and `self._is_initialized` to `False`.

### ToolModule Tool Registration Flow
1. `ToolModule` is initialized with a list of `tool_functions`.
2. `initialize()` is called: It iterates over `self._tool_functions`, calling `self.tools.register_tool(fn.__name__, fn)` for each function.
3. After registration, `self._instance` is set to `self`, and `_is_initialized` is set to `True`.

## Changing it
### Adding a new custom module type
1. Inherit from `BaseModule`.
2. Implement the `initialize(self, *args, **kwargs)` method to contain the specific setup logic for your module.
3. Override `get_instance()` if custom pre-initialization checks are required, though the default behavior handles the check.

### Modifying ToolModule's tool registration
1. Modify the loop within `ToolModule.initialize()` to alter how `fn.__name__` or `fn` is passed to `self.tools.register_tool()`.
2. Ensure any changes to tool naming conventions are reflected in how the module is instantiated by the registry.

## Contracts & pitfalls
- `get_instance()` will log an error if called before `initialize()` has been successfully called, even if the module object exists.
- `ToolModule` relies on `ToolCategory` for its structure; ensure the `category` or `module_name` logic is correct for agent discovery.
- `shutdown()` explicitly resets `self._instance` and `self._is_initialized`, making subsequent calls to `get_instance()` fail until `initialize()` is called again.
- `BaseModule.initialize()` checks `self._is_initialized` first; calling it multiple times without a shutdown will result in a warning log.

## Configuration
No configuration.
