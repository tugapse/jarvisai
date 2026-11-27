## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ModuleRegistry** | [services/module_registry.py](/services/module_registry.py) |

This component serves as the central Plugin Manager for the JARVIS system, responsible for discovering, loading, managing, and unloading various functional modules. Its primary responsibility is to abstract the complexity of module instantiation, allowing the core application to access specialized capabilities (like voice processing, knowledge retrieval, or filesystem tools) via a unified interface.

Architecturally, the `ModuleRegistry` acts as a critical service layer component. It orchestrates the bootstrapping process by checking configuration settings against a defined manifest of available modules. It integrates with the [EngineManager](/ai/services/engine_manager.md) to determine engine availability and uses the [ProgramConfig](/ai/config.md) to govern which features are active, thereby controlling the application's runtime capabilities.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModuleRegistry` | Class | Manages the lifecycle of all active modules. |
| `__getitem__` | Method | Retrieves an active module instance by its string key (e.g., `prog.modules['voice']`). Returns `None` if the key is not found. |
| `items` | Method | Returns a view of all currently active modules as `(module_name, BaseModule)` pairs. |
| `load_all` | Method | Iterates through the internal manifest, checks configuration flags, and instantiates all modules deemed enabled. |
| `tool_categories` | Method | Returns a list containing only the active modules that implement the `ToolModule` interface. |
| `tool_functions` | Method | Aggregates all callable tools exposed by all active `ToolModule` instances into a dictionary `{tool_name: callable}`. |
| `unload_module` | Method | Safely shuts down and removes a single module instance from the active registry, respecting module-specific unload/shutdown hooks. |
| `unload_all` | Method | Initiates a controlled shutdown sequence, unloading every module currently active in the registry. |
| `shutdown` | Method | Alias for `unload_all`, ensuring compatibility with existing shutdown calls. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry maintains a manifest mapping module names to loading functions. During initialization, it populates a set of default enabled modules based on configuration and engine availability. The `load_all` method dynamically resolves enablement status by checking configuration keys (e.g., `VOICE_ENABLED`). Tool modules are loaded via `importlib` and initialized through a `create_module()` pattern.
- **Side Effects:** The component reads configuration settings from the provided `ProgramConfig`. It interacts with the filesystem implicitly when loading modules that rely on paths (e.g., `_load_vector_memory_logic` uses `func.get_root_directory()`). It logs events via `ai.functions` and attempts to join threads during module unloading.
- **Error Handling:** Catch blocks are extensively used during module loading (`_load_tool_module`, `_load_vector_memory_logic`, etc.) to catch `ImportError` or general exceptions, logging the failure via `func.error` and returning `None` instead of crashing the registry.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramConfig` — The global configuration object passed during initialization, used to check feature enablement flags and retrieve runtime settings.

**Module Dependencies:**
- **Standard/External:** `typing`, `importlib`
- **Internal:** [ai.entities.model_enums.EngineType](/ai/entities/model_enums.md), [ai.modules.base_module.BaseModule](/ai/modules/base_module.md), [ai.services.engine_manager.EngineManager](/ai/services/engine_manager.md), [ai.config.ProgramConfig](/ai/config.md), [ai.config.ProgramSetting](/ai/config.md), [ai.functions](/ai/functions.md)