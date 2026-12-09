# EngineManager (`ai/services/engine_manager.py`)

This file manages the lifecycle of AI models, including checking for engine installation, generating default configurations, loading configurations from disk, and instantiating specific LLM objects based on configuration.

## Look here to
- determine if a specific model or engine type is currently marked as installed in `installed_engines.json`
- generate a default configuration dictionary for a new model based on its `ModelType`
- load a complete model configuration from a specified JSON file path
- instantiate an LLM instance by selecting the correct creation method based on `model_type`
- understand the flow for loading a GGUF model, including required properties like `gguf_filename`
- see how the system handles the selection between Gemini API and Vertex AI configurations

## Not here
- The specific logic for how a model runs or generates tokens (handled by `ai/core/llms/base_llm.py`).
- The definition of available tools (managed by `ai/tools/tool_registry.py`).
- The core logic for process state management (handled by `ai/services/process_manager.py`).

## How it works
### Checking Engine Installation
1. `EngineManager.is_engine_installed` checks environment variable `AI_ENGINE_STATUS_FILE` first.
2. If not set, it checks for the file in paths derived from `sys.executable` (for frozen executables) or relative to the project root (for standard execution).
3. It loads `installed_engines.json` and checks the state for the corresponding engine ID derived from `ModelType` and `EngineType`.

### Loading Model Configuration
1. `EngineManager.load_config` verifies the `filepath` exists.
2. It attempts to parse the file using `json.load`.
3. It logs success or raises `FileNotFoundError` or `json.JSONDecodeError` upon failure.

### Instantiating a Model Instance
1. `EngineManager.load_model_instance` extracts `model_name` and `model_type_str` from `model_config`.
2. It validates that both fields exist and that `model_type_str` maps to a valid `ModelType`.
3. It calls `EngineManager.is_engine_installed` to ensure the required engine is present; if not, it raises `ValueError`.
4. It constructs `model_params` and `other_llm_kwargs` from `model_properties`.
5. It uses a conditional block to call the appropriate private creation method (`_create_causal_lm`, `_create_ollama_model`, etc.) based on `model_type`.
6. The resulting `BaseModel` instance is stored in the process state via `ProcessManager.set_state("model", model_name)`.

### Creating a Causal LM
1. `EngineManager._create_causal_lm` imports `HuggingFaceModel` from `ai/core/llms/huggingface_model.py`.
2. It instantiates `HuggingFaceModel` using parameters from `model_config`.

### Creating a GGUF Model
1. `EngineManager._create_gguf_model` requires `gguf_filename` from `model_properties`.
2. It imports `GGUFImageLLM` from `ai/core/llms/gguf_model.py`.
3. It instantiates `GGUFImageLLM` using properties like `n_ctx`, `n_gpu_layers`, and `gguf_filename`.

## Changing it
### Changing Default Model Parameters
1. Modify `EngineManager.generate_default_config` to alter default values for `max_new_tokens`, `temperature`, etc., for a specific `ModelType`.
2. If adding a new `ModelType`, update the logic in `EngineManager.load_model_instance` to call a new creation method.

### Adding Support for a New LLM Type
1. Implement a new private creation method (e.g., `_create_new_llm_model`) matching the signature of existing creation methods.
2. Update `EngineManager.load_model_instance` to include a new `elif` block calling the new creation method for the new `ModelType`.
3. Ensure the new LLM type is registered in `ai/entities/model_enums.py` and its corresponding implementation exists in `ai/core/llms/`.

## Contracts & pitfalls
- `is_engine_installed` relies heavily on the structure of `installed_engines.json` and the correct mapping defined internally.
- `load_model_instance` assumes that if `model_type` is present, the corresponding engine must be installed, otherwise it fails early.
- `_create_gguf_model` strictly requires `gguf_filename` to be present in `model_properties` or it raises a `ValueError`.
- The logic for determining the configuration path in `is_engine_installed` is complex and depends on whether the code is running as a standard script or a frozen executable.

## Configuration
AI_ENGINE_STATUS_FILE: Controls the path to the `installed_engines.json` file used by `is_engine_installed`. Default is determined by execution context (project root, executable directory, or bundled path).
