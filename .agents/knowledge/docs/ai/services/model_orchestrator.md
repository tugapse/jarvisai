## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ModelOrchestrator | [ai/services/model_orchestrator.py](/ai/services/model_orchestrator.py) |

This component is responsible for managing the entire lifecycle of language models within the application. Its primary responsibility is to locate, load, configure, and maintain the state of the active LLM instance, abstracting away the complexities of model discovery and initialization. It ensures that when a new model is requested, the previously active model is gracefully shut down before the replacement is loaded.

The `ModelOrchestrator` acts as a central service layer within the application architecture. It coordinates interactions between configuration management ([ai/config.md]), file system navigation ([ai/services/directory_manager.md]), and the core model loading mechanism ([ai/services/engine_manager.md]). It integrates specialized components like the GPU advisor ([ai/services/gpu_advisor.md]) to handle memory constraints during loading.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelOrchestrator.config_folders()` | Static Method | Returns a list of directories containing model configuration files, ordered by priority (user models first). |
| `ModelOrchestrator.find_config_file()` | Static Method | Searches for and returns the absolute path of a specific model configuration file based on a provided name. |
| `ModelOrchestrator.list_config_files()` | Static Method | Scans all configured model directories and returns a dictionary mapping configuration keys to their absolute file paths. |
| `ModelOrchestrator.load()` | Method | Loads a specified language model instance, handling configuration resolution, shutdown of previous models, and error fallback mechanisms. |
| `ModelOrchestrator._load_via_server()` | Static Method | Attempts to route model loading through a running local JARVIS server instance. |
| `ModelOrchestrator._init_model_params()` | Method | Updates the internal `model_params` dictionary based on the options available in the currently loaded LLM. |
| `ModelOrchestrator.get_params()` | Method | Retrieves the current set of configuration parameters associated with the active model. |
| `ModelOrchestrator.get_chat_name()` | Method | Retrieves the designated name used to identify the context of the currently active model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `load` method first attempts to resolve the configuration file path using `find_config_file`. If configuration data is not provided, it loads it via `EngineManager.load_config`. It then checks if the requested model differs from the active one, initiating a shutdown if necessary. Loading proceeds either directly via `EngineManager.load_model_instance` or through a server route via `_load_via_server`. Critical memory errors trigger a fallback mechanism involving `GpuAdvisor` to attempt partial loading or resolution.
- **Side Effects:** Interacts with the filesystem (reading config files via `os.path` and `os.walk`), potentially interacts with external services (via `LocalServerFinder` in `_load_via_server`), and manages the state of the active LLM instance, which implies resource allocation (GPU/CPU memory).
- **Error Handling:** Catches `GpuMemoryError` to initiate fallback logic using `GpuAdvisor`. It also catches general exceptions during loading, logging them via `ai.functions.error` and exiting the process if `raise_errors` is False.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `typing`
- **Internal:** [ai/functions.md] (as `func`), [ai/services/directory_manager.md] (as `DirectoryManager`), [ai/services/engine_manager.md] (as `EngineManager`), [ai/core/llms/load_errors.md] (as `GpuMemoryError`), [ai/core/llms/base_llm.md] (as `ModelParams`, `BaseModel`), [ai/config.md] (as `ProgramConfig`, `ProgramSetting`), [ai/tools/tool_registry.md] (as `ToolRegistry`), [ai/services/gpu_advisor.md] (as `GpuAdvisor`), [ai/services/local_server.md] (as `LocalServerFinder`, `client_config`)
