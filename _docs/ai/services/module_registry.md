## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ModuleRegistry | [/ai/services/module_registry.py](/ai/services/module_registry.py) |

This component serves as the central Plugin Manager for the JARVIS system, responsible for discovering, loading, and managing various functional modules dynamically. Its primary responsibility is to maintain a registry of active modules, allowing the application to access specific functionalities (like voice processing, knowledge retrieval, or tool execution) via a unified interface.

It acts as a critical service layer within the application architecture. It relies on the global configuration provided by [ai/config.md] to determine which modules to instantiate. It interfaces with [ai/services/engine_manager.md] to check for necessary hardware or software dependencies before loading specialized modules like [ai/modules/voice/vibe_module.md] or [ai/modules/vector_memory/vector_memory_module.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModuleRegistry.__getitem__(key: str)` | Method | Retrieves an active module instance by its registered key. Returns `None` if the key is not found. |
| `ModuleRegistry.items()` | Method | Returns a view of all currently active modules as `(module_name, BaseModule)` pairs. |
| `ModuleRegistry.load_all()` | Method | Iterates through all configured modules, checks configuration flags, and instantiates/loads all enabled modules into the active registry. |
| `ModuleRegistry.unload_module(name: str)` | Method | Safely shuts down and removes a single specified module from the active registry, handling resource cleanup. |
| `ModuleRegistry.unload_all()` | Method | Initiates a controlled shutdown sequence, unloading every module currently active in the registry. |
| `ModuleRegistry.shutdown()` | Method | Alias for `unload_all()`, ensuring compatibility with existing shutdown calls. |
| `ModuleRegistry.tool_categories()` | Method | Returns a list containing only the active modules that implement the `ToolModule` interface. |
| `ModuleRegistry.tool_functions()` | Method | Aggregates all callable tools exposed by all active tool modules into a dictionary mapping tool names to their callable functions. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry uses a manifest dictionary to map module names to loading functions. `load_all` iterates this manifest, checking the `ProgramConfig` for enablement flags (e.g., `VOICE_ENABLED`). If enabled, it executes the corresponding loader function, which handles engine checks and instantiation before adding the module to `_active_modules`. Unloading involves checking for `unload()` or `shutdown()` methods and joining associated threads.
- **Side Effects:** Reads from the filesystem (via `config.json` in `_write_missing_keys`), interacts with the network/external state via `EngineManager.is_engine_installed`, and logs via `ai/functions.md`.
- **Error Handling:** Catches exceptions during module loading (e.g., `ImportError` in `_load_tool_module`) and logs them using `ai/functions.md`. It also wraps configuration writing in a `try...except` block to prevent configuration errors from halting the entire boot process.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramConfig` — Holds the global application settings, used to determine module enablement and configuration parameters (e.g., database paths, weights).

**Module Dependencies:**
- **Standard/External:** `typing`
- **Internal:** [ai/entities/model_enums.md] (EngineType), [ai/modules/base_module.md] (BaseModule, ToolModule), [ai/services/engine_manager.md] (EngineManager), [ai/config.md] (ProgramConfig, ProgramSetting), [ai/functions.md] (func), [ai/modules/knowledge/knowledge_module.md] (KnowledgeModule), [ai/modules/vector_memory/vector_memory_module.md] (VectorMemoryModule), [ai/modules/voice/vibe_module.md] (VibeVoiceModule)
