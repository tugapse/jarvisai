# ModuleRegistry (`src/ai/services/module_registry.py`)

This file manages the lifecycle, loading, and access of all available JARVIS modules, acting as the central plugin manager for the system.

## Look here to
- How to enable or disable specific modules like 'voice' or 'knowledge' via configuration?
- Where to find the list of all built-in tool modules (e.g., 'tools_filesystem')?
- How to retrieve the active instance of a specific module using dictionary-style access (e.g., `prog.modules['voice']`)?
- How to trigger a clean shutdown of all loaded modules?
- What are the specific initialization steps for the 'voice' module, including checking for the Voice Engine?
- How to ensure all module configuration keys are persisted in `config.json` even if they are missing?

## Not here
- The specific implementation details of any individual module (e.g., how `VectorMemoryModule` stores data) ([ai/modules/vector_memory/vector_memory_module.md]).
- The definition of the base module interface ([ai/modules/base_module.md]).
- The logic for installing external engines ([ai/services/engine_manager.md]).

## How it works
### Loading all modules
1. `ModuleRegistry.__init__` sets up the `_manifest` containing loaders for 'voice', 'vector_memory', 'knowledge', and built-in tools.
2. `ModuleRegistry.load_all` iterates through the `_manifest`.
3. For each module, it checks `ProgramConfig` for the `MOD_NAME_ENABLED` key.
4. If the key is missing, it defaults to the module being in `_enabled_by_default`. If the key exists, it uses the boolean/string value from the config.
5. If `should_load` is true, the corresponding `loader_func` is called to create an instance, which is then stored in `self._active_modules`.
6. `ModuleRegistry._write_missing_keys` ensures any configuration keys checked but not present are written to `config.json` with their determined default value.

### Unloading a single module
1. `ModuleRegistry.unload_module` is called with a module `name`.
2. It retrieves the instance from `self._active_modules`.
3. It attempts to call `instance.unload()` or `instance.shutdown()`.
4. It attempts to join the module's thread if it exists and is alive.
5. The module is removed from `self._active_modules`.

### Global shutdown
1. `ModuleRegistry.unload_all` iterates over a copy of `self._active_modules.keys()`.
2. For each name, it calls `self.unload_module(name)` to ensure controlled resource release.

## Changing it
### Adding a new module type (e.g., 'new_module')
1. Add a new entry to `self._manifest` in `__init__`, pointing to a new private loading method (e.g., `self._load_new_module_logic`).
2. Implement `_load_new_module_logic` to handle imports and instantiation for the new module.
3. Update `self._enabled_by_default` if the module should be active by default.
4. Update `ModuleRegistry.load_all` logic if the new module requires special configuration checks beyond the standard `MOD_NAME_ENABLED` pattern.

### Modifying default tool modules
1. Change the tuple `TOOL_MODULES` in `__init__` to include or exclude specific tool names.
2. If a tool is removed from `TOOL_MODULES`, ensure its corresponding configuration key is handled correctly during `load_all` if it was previously enabled by default.

## Contracts & pitfalls
- Module loading relies on the existence of the corresponding module path (e.g., `ai.modules.tools_filesystem`) being importable. Failure results in an error log and `None` return.
- `load_all` relies on `ProgramConfig.get()` handling exceptions gracefully when checking configuration keys.
- `unload_module` assumes that if `unload()` or `shutdown()` methods exist, they are sufficient for cleanup; thread joining is a secondary safeguard.
- The `_write_missing_keys` method modifies `self.config.config` and calls `self.config.add_missing_to_file`, meaning this registry directly writes to the persistent configuration file.

## Configuration
- `ProgramConfig`: Controls module activation via keys like `VOICE_ENABLED`, `KNOWLEDGE_ENABLED`, etc.
- `ProgramSetting.VOICE_FILE`: Controls the default voice file name used by `_load_voice_logic`. Default is `"pt-Spk1_man"`.
- `ProgramSetting.VECTOR_DB_PATH`: Controls the database path for vector memory and knowledge modules. Default is derived from `func.get_root_directory() + "/databases"`.
- `ProgramSetting.VECTOR_RECENCY_WEIGHT`: Controls the recency weight for vector memory. Default is `1.0`.
- `ProgramSetting.VECTOR_IMPORTANCE_WEIGHT`: Controls the importance weight for vector memory. Default is `1.0`.
- `ProgramSetting.VECTOR_RELEVANCE_WEIGHT`: Controls the relevance weight for vector memory. Default is `1.0`.
- `ProgramSetting.LTM_LLM_IMPORTANCE`: Controls if LLM importance is used in vector memory. Default is `False`.
- `ProgramSetting.LTM_EXPIRE_DAYS`: Controls the expiration period for vector memory. Default is `None` (if not present).
- `ProgramSetting.KNOWLEDGE_SOURCES`: A list of sources for the KnowledgeModule. Default is `[]`.
- `ProgramSetting.KNOWLEDGE_SEMANTIC`: Determines if semantic search is used for knowledge. Default is determined by `EngineManager.is_engine_installed(EngineType.VECTOR_MEMORY)`.
