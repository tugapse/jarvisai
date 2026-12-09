# ModuleRegistry (`src/ai/services/module_registry.py`)

This file manages the lifecycle, loading, and access of all available JARVIS modules, including built-in tools, voice, vector memory, and knowledge components.

## Look here to
- How do I enable or disable a specific module like 'knowledge' or 'vector_memory' via configuration?
- Where is the logic to load all modules based on the current `ProgramConfig`?
- How can I retrieve the active instance of a specific module (e.g., `prog.modules['voice']`)?
- What is the correct procedure for safely shutting down all running modules?
- How are the built-in tool categories registered and exposed?

## Not here
- The specific implementation details of a module (e.g., how `VibeVoiceModule` preloads) are in [ai/modules/voice/vibe_module.md](/ai/modules/voice/vibe_module.md).
- The definition of what constitutes a `BaseModule` is in [ai/modules/base_module.md](/ai/modules/base_module.md).
- The specific configuration keys for engine installation checks are managed by [ai/services/engine_manager.md](/ai/services/engine_manager.md).

## How it works
### Loading all modules
1. `ModuleRegistry.__init__` initializes the manifest, setting defaults based on `EngineManager.is_engine_installed` and `self.TOOL_MODULES`.
2. `ModuleRegistry.load_all` iterates through `self._manifest`.
3. For each module, it checks the configuration using keys like `"{mod_name.upper()}_ENABLED"`.
4. If the config key is missing, it uses the default set in `self._enabled_by_default`.
5. If the config key exists, it evaluates the value (string or boolean) to determine `should_load`.
6. If `should_load` is true, the corresponding `loader_func()` is called to instantiate the module, and the instance is stored in `self._active_modules`.
7. `self._write_missing_keys` is called to persist any default settings into `config.json`.

### Unloading all modules
1. `ModuleRegistry.unload_all` retrieves a list of current module names.
2. It iterates over this list, calling `self.unload_module(name)` for each.
3. `self.unload_module` checks for `unload()` or `shutdown()` methods on the instance, attempts to join any associated thread, and removes the entry from `self._active_modules`.

## Changing it
### Adding a new module type (e.g., 'new_feature')
1. Define the loading logic (e.g., `_load_new_feature_logic`) which returns an instance of the new module type.
2. Add an entry to `self._manifest` mapping `"new_feature"` to `self._load_new_feature_logic`.
3. Determine the default enablement status and add `"new_feature"` to `self._enabled_by_default` if it should be on by default.
4. Update `ai/config.py` or related configuration files if new default settings are required for this module.

### Modifying default module enablement
1. Locate the relevant module name in `self._enabled_by_default` within `__init__`.
2. Change the logic that adds the module name to this set (e.g., changing the condition for adding "vector_memory").
3. Ensure the corresponding configuration key (`"{mod_name.upper()}_ENABLED"`) is handled correctly in `load_all`.

## Contracts & pitfalls
- The `load_all` method relies on `self.config.get(config_key, None)` to determine enablement; if `config.get` raises an exception, the module is treated as if it were not explicitly enabled/disabled.
- `_write_missing_keys` assumes `self.config.config` is mutable and that `self.config.add_missing_to_file` can successfully write to `config.json`.
- Module unloading relies on the instance having either a `.unload()` or `.shutdown()` method, and an optional `.thread` attribute for joining.
- Tool functions are aggregated by iterating over active modules and calling `mod.get_instance().tools.get_tools()`, requiring all tool modules to adhere to this structure.

## Configuration
- `VOICE_FILE`: Controls the default voice file name used by VibeVoiceModule. Default: "pt-Spk1_man".
- `VECTOR_DB_PATH`: Controls the path used for Vector Memory storage. Default: Root directory + "/databases".
- `VECTOR_RECENCY_WEIGHT`: Controls the recency weight for vector memory. Default: 1.0.
- `VECTOR_IMPORTANCE_WEIGHT`: Controls the importance weight for vector memory. Default: 1.0.
- `VECTOR_RELEVANCE_WEIGHT`: Controls the relevance weight for vector memory. Default: 1.0.
- `LTM_LLM_IMPORTANCE`: Controls whether LLM importance is used in vector memory. Default: False.
- `KNOWLEDGE_SOURCES`: A list of sources used by KnowledgeModule. Default: [].
- `KNOWLEDGE_SEMANTIC`: Determines if KnowledgeModule should use vector search. Default: Determined by `EngineManager.is_engine_installed(EngineType.VECTOR_MEMORY)`.
- `*_ENABLED`: Boolean/string flags (e.g., `VECTOR_MEMORY_ENABLED`) that control whether a module is loaded during `load_all`. Default: Determined by `self._enabled_by_default` logic.
