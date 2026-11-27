## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ModelOrchestrator | [services/model_orchestrator.py](/services/model_orchestrator.py) |

This component is responsible for managing the entire lifecycle of language models within the application. Its primary duty is to locate, load, configure, and maintain the active LLM instance based on specified configuration names, ensuring that the correct model parameters and chat identity are tracked throughout the session.

It functions as a core service layer component, acting as the central point of interaction between the application logic and the underlying model execution engines. It relies on [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md) to find configuration paths and [ai.services.engine_manager.EngineManager](/ai/services/engine_manager.md) to handle the actual instantiation of the model object.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelOrchestrator.config_folders()` | Static Method | Returns a list of directories containing model configurations, ordered by priority (user then system). |
| `ModelOrchestrator.find_config_file(model_config_name)` | Static Method | Searches for and returns the absolute path to a specific model configuration file, respecting path restrictions. |
| `ModelOrchestrator.list_config_files()` | Static Method | Scans all configured model directories and returns a dictionary mapping configuration keys to their file paths. |
| `ModelOrchestrator.load(...)` | Method | Loads a specific LLM instance. It handles configuration resolution, model shutdown/startup, and GPU memory fallback logic. |
| `ModelOrchestrator.get_params()` | Method | Retrieves the current set of configuration parameters for the active model. |
| `ModelOrchestrator.get_chat_name()` | Method | Retrieves the designated chat name associated with the currently active model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `load` method first attempts to resolve the configuration file path using `find_config_file`. If loading fails, it may trigger a GPU memory fallback mechanism via `GpuAdvisor`. If successful, it shuts down any existing LLM, initializes the new instance via `EngineManager.load_model_instance`, and updates internal state variables (`active_model_name`, `model_chat_name`, `model_params`).
- **Side Effects:** Reads from the filesystem (via `os` and `DirectoryManager`) to locate and load configuration files. It may interact with external resources during model loading (e.g., GPU memory allocation). It calls `self.llm.request_shutdown()` when switching models.
- **Error Handling:** Catches `GpuMemoryError` to initiate a fallback process using `GpuAdvisor`. It also catches general `Exception` during loading, either exiting the process (`sys.exit(1)`) or propagating the error based on the `raise_errors` flag.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `typing`
- **Internal:** [ai.functions.func](/ai/functions.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.services.engine_manager.EngineManager](/ai/services/engine_manager.md), [ai.core.llms.load_errors.GpuMemoryError](/ai/core/llms/load_errors.md), [ai.core.llms.base_llm.ModelParams](/ai/core/llms/base_llm.md), [ai.config.ProgramConfig](/ai/config.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md), [ai.services.gpu_advisor.GpuAdvisor](/ai/services/gpu_advisor.md)