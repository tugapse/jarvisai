## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ModelOrchestrator | [/ai/services/model_orchestrator.py](/ai/services/model_orchestrator.py) |

This component is responsible for managing the entire lifecycle of language models within the application. Its primary responsibility is to locate, load, and maintain the state of a specific LLM instance based on configuration names, handling complex initialization logic including server routing, GPU memory constraints, and configuration overrides.

The `ModelOrchestrator` acts as a central service layer component, sitting between the application logic and the low-level model loading mechanisms provided by [EngineManager](/ai/services/engine_manager.md). It utilizes [DirectoryManager](/ai/services/directory_manager.md) to find configuration paths and relies on [ProgramConfig](/ai/config.md) for global settings, ensuring that the correct LLM instance is available for use by other parts of the system.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelOrchestrator.config_folders()` | Static Method | Returns a list of directories containing model configurations, prioritized from user-specific to system-wide. |
| `ModelOrchestrator.find_config_file()` | Static Method | Locates the absolute path to a model configuration JSON file based on a provided name, respecting folder priority and path safety. |
| `ModelOrchestrator.list_config_files()` | Static Method | Scans all configured model directories and returns a dictionary mapping configuration keys to their absolute file paths. |
| `ModelOrchestrator.load()` | Method | Loads a specific language model instance. It handles configuration resolution, shutdown of existing models, and specialized loading paths (server or GPU fallback). |
| `ModelOrchestrator.get_params()` | Method | Retrieves the current set of configuration parameters associated with the active LLM. |
| `ModelOrchestrator.get_chat_name()` | Method | Retrieves the designated chat name for the currently active model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `load` method orchestrates the loading process. It first attempts to resolve configuration data either from provided arguments or by searching configuration folders using `find_config_file`. If loading fails, it checks for `GpuMemoryError` and delegates to [GpuAdvisor](/ai/services/gpu_advisor.md) for partial loading or resolution. It manages the state by calling `request_shutdown()` on the previous LLM before loading a new one. The `_load_via_server` method attempts to route the request through a running server via [LocalServerFinder](/ai/services/local_server.md).
- **Side Effects:** Reads from the filesystem (via `os.walk` and `os.path.isfile` in `list_config_files` and `find_config_file`), interacts with external processes/servers (via `_load_via_server`), and potentially calls `sys.exit(1)` on critical failures when `raise_errors` is false.
- **Error Handling:** Catches `GpuMemoryError` to initiate GPU fallback logic. It also catches general `Exception` during loading, logging a critical error via [ai.functions](/ai/functions.md) and exiting if `raise_errors` is false.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.services.directory_manager.py](/ai/services/directory_manager.md), [ai.services.engine_manager.py](/ai/services/engine_manager.md), [ai.core.llms.load_errors.py](/ai/core/llms/load_errors.md), [ai.core.llms.base_llm.py](/ai/core/llms/base_llm.md), [ai.config.py](/ai/config.md), [ai.tools.tool_registry.py](/ai/tools/tool_registry.md), [ai.services.gpu_advisor.py](/ai/services/gpu_advisor.md), [ai.services.local_server.py](/ai/services/local_server.md), [ai.color.py](/ai/color.md)
