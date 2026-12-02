## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| EngineManager | /ai/services/engine_manager.py |

This component is responsible for the lifecycle management of language model configurations and instances within the application. Its primary duties include validating if a required model engine is installed, generating default configuration structures, persisting and loading model settings from JSON files, and finally, instantiating the correct `BaseModel` implementation based on the configuration.

It serves as a central service layer within the application architecture. It acts as a factory, utilizing specific LLM implementations found in modules like [ai/core/llms/huggingface_model.md] or [ai/core/llms/ollama_model.md] after verifying prerequisites using checks against [ai/tools/tool_registry.md] and configuration files.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `EngineManager.is_engine_installed` | Static Method | Checks the installed_engines.json config manually by stepping up from src/ai/services/ to the project root. |
| `EngineManager.generate_default_config` | Static Method | Generates a default model configuration dictionary based on a provided model name and type. |
| `EngineManager.load_config` | Static Method | Loads and parses a JSON model configuration file from the specified filepath. |
| `EngineManager.save_config` | Static Method | Saves a model configuration dictionary to a specified JSON file path. |
| `EngineManager.load_model_instance` | Static Method | Loads and instantiates an LLM model based on the provided model configuration dictionary, ensuring the engine is installed first. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `load_model_instance` method orchestrates the loading process: it first verifies engine installation via `is_engine_installed`, then parses the configuration, and finally dispatches instantiation to private methods (`_create_causal_lm`, `_create_ollama_model`, etc.) corresponding to the `ModelType`. Configuration loading/saving relies on standard JSON serialization/deserialization.
- **Side Effects:** Reads from the filesystem (checking `installed_engines.json`, loading/saving configuration files) and interacts with external state via `ProcessManager.set_state`.
- **Error Handling:** Catches `FileNotFoundError` and `json.JSONDecodeError` during configuration loading, logging errors via [ai/functions.md]. It specifically handles `GpuMemoryError` during model instantiation, allowing the caller to attempt alternatives.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_ENGINE_STATUS_FILE` — Specifies the absolute path to the `installed_engines.json` file, overriding default search logic.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `sys`, `typing`
- **Internal:** [ai/functions.md], [ai/entities/model_enums.md], [ai/core/llms/base_llm.md], [ai/services/process_manager.md], [ai/core/llms/load_errors.md], [ai/tools/tool_registry.md], [ai/color.md]
