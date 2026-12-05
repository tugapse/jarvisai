# BaseModule (`src/ai/modules/base_module.py`)

This file defines the foundational classes, `BaseModule` and `ToolModule`, which serve as the blueprint for all pluggable components within the system, managing initialization, tool registration, and lifecycle.

## Look here to
- How do I implement a new, custom module that follows the standard lifecycle?
- Where should I register module-specific tools for a component?
- What is the correct flow for ensuring a module is initialized before its instance is accessed?
- How do I ensure a module cleans up its state correctly upon shutdown?

## Not here
- The specific implementation details of logging functions are in [ai/functions.md](/ai/functions.md).
- The definition of tool categories is handled by [ai/tools/category.md](/ai/tools/category.md).
- The overall system initialization sequence is likely managed in [__init__.md](/__init__.md).

## How it works
### BaseModule Initialization Flow
1. An instance of `BaseModule` is created, setting `module_name`, `kwargs`, and initializing `self.tools`.
2. To start the module, `initialize()` is called. If `self._is_initialized` is true, it logs a warning and exits. Otherwise, it logs initialization and sets `self._is_initialized = True`.
3. Accessing the engine via `get_instance()` checks `self._is_initialized`; if false, it calls `func.error` and returns nothing usable. If true, it returns `self._instance`.
4. The module can be gracefully stopped via `shutdown()`, which resets `self._instance` and `self._is_initialized` to false.

### ToolModule Initialization Flow
1. An instance of `ToolModule` is created, accepting `tool_functions` and metadata.
2. Calling `initialize()` iterates over `self._tool_functions`, registering each function using `self.tools.register_tool(fn.__name__, fn)`.
3. After registration, `self._instance` is set to `self`, and `self._is_initialized` is set to `True`.
4. `get_instance()` automatically calls `initialize()` if the module is not yet initialized, ensuring the tools are registered before returning `self._instance`.

## Changing it
### Implementing a New Custom Module
1. Inherit from `BaseModule`.
2. Override the `initialize()` method to contain the specific setup logic for your module.
3. Implement logic in `get_instance()` or use subclass properties if the engine instance needs to be more complex than `self`.
4. Ensure you call `super().initialize()` if you need to respect the existing initialization guard logic.

### Modifying Tool Registration in ToolModule
1. Locate the `ToolModule.__init__` method.
2. Modify how `self._tool_functions` is populated, as this list dictates which tools are registered.
3. If you change the structure of the input tools, you may need to update how `ToolModule.initialize()` iterates over them.

## Contracts & pitfalls
- `BaseModule.get_instance()` will raise an error via `func.error` if `initialize()` has not been called first.
- `ToolModule` relies on the `ToolCategory` interface for its `category` and `description` properties.
- `ToolModule.initialize()` must be called to populate `self.tools` before any other module accesses the tools via `get_tools()`.
- `BaseModule.shutdown()` resets the state, making the module unusable until `initialize()` is called again.

## Configuration
No configuration.
