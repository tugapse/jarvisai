# EngineManager (`src/ai/services/engine_manager.py`)

This file manages the lifecycle of LLM models, handling configuration loading, engine installation checks, and instantiation of various model types.

## Look here to
- determine if a specific model or engine is configured as installed in `installed_engines.json`
- generate a default configuration dictionary for a new model type
- load and parse an existing model configuration from a JSON file
- instantiate an LLM model instance based on its configuration dictionary
- understand the specific instantiation logic for GGUF, Gemini, or OpenAI models

## Not here
- The definition of specific LLM model implementations (e.g., `HuggingFaceModel`): see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The structure of the configuration dictionary itself: see [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The process of running the installed engine: see [ai/services/process_manager.md](/ai/services/process_manager.md).

## How it works
### Checking Engine Installation
1. `EngineManager.is_engine_installed` determines the path to `installed_engines.json` by checking `AI_ENGINE_STATUS_FILE` environment variable, or by inspecting the execution environment (frozen/standard), defaulting to a path relative to the project root.
2. If the file exists, it loads the JSON and checks the state for the corresponding `engine_id` derived from `module_type` and `module_name`.
3. If the engine ID is not mapped, it returns `True` (allowing the model to proceed).

### Loading Model Configuration
1. `EngineManager.load_config` verifies the `filepath` exists.
2. It attempts to parse the file content as JSON, logging errors if `FileNotFoundError` or `json.JSONDecodeError` occurs.

### Instantiating an LLM Model
1. `EngineManager.load_model_instance` retrieves `model_name` and `model_type` from `model_config`.
2. It validates that both fields are present and that `model_type_str` maps to a valid `ModelType`.
3. It calls `EngineManager.is_engine_installed` to ensure the required engine is present; if not, it raises a `ValueError`.
4. It constructs `model_params` and `other_llm_kwargs` from `model_properties`.
5. Based on `model_type`, it calls the appropriate private creation method (`_create_causal_lm`, `_create_gemini_model`, etc.).
6. The chosen model instance is returned, and `ProcessManager.set_state("model", model_name)` is called.

### Creating Causal LM
1. `EngineManager._create_causal_lm` imports `HuggingFaceModel` and instantiates it using parameters from `model_config`.

### Creating Seq2Seq LM
1. `EngineManager._create_seq2seq_lm` imports `T5Model` and instantiates it using parameters from `model_config`.

### Creating Ollama Model
1. `EngineManager._create_ollama_model` imports `OllamaModel` and instantiates it using parameters from `model_config`.

### Creating GGUF Model
1. `EngineManager._create_gguf_model` extracts specific properties like `gguf_filename` and `n_ctx`.
2. It validates that `gguf_filename` is present.
3. It imports `GGUFImageLLM` and instantiates it, passing specific properties like `n_gpu_layers` and `mmproj_filename`.

### Creating Gemini Model
1. `EngineManager._create_gemini_model` imports `GeminiAPIModel` and instantiates it, checking for `vertex_ai` in `other_llm_kwargs`.

### Creating OpenAI Model
1. `EngineManager._create_openai_model` imports `OpenAIAPIModel` and instantiates it using parameters from `model_config`.

### Creating Jarvis Model
1. `EngineManager._create_jarvis_model` imports `JarvisAiModel` and instantiates it, ensuring `n_ctx` is passed if present in `model_properties`.

## Changing it
### Adding a new LLM Model Type
1. Define the new model type in `ai/entities/model_enums.py`.
2. Implement a new private creation method (e.g., `_create_new_model`) in `EngineManager` that imports the corresponding LLM class from `ai/core/llms/`.
3. Update `EngineManager.load_model_instance` to include a new `elif` block calling the new creation method.
4. Update `EngineManager.is_engine_installed` mapping if the new type requires engine status tracking.

### Modifying Default Model Properties
1. Change the default values within `EngineManager.generate_default_config` for the relevant `ModelType`.
2. If the change affects specific model types (e.g., `SEQ2SEQ_LM`), adjust the conditional logic within `generate_default_config`.

## Contracts & pitfalls
- `is_engine_installed` relies on `installed_engines.json` being present in predictable locations based on environment variables or execution context.
- `load_model_instance` requires `model_name` and `model_type` to be present in the configuration dictionary, otherwise it raises `ValueError`.
- `_create_gguf_model` strictly requires `gguf_filename` to be present in `model_properties` or it raises `ValueError`.
- `GpuMemoryError` during instantiation is caught and re-raised in `load_model_instance` to allow the caller to attempt alternative models.
- The mapping in `is_engine_installed` must be kept in sync with `ModelType` and `EngineType` definitions.

## Configuration
AI_ENGINE_STATUS_FILE: Path to the JSON file tracking installed engines. Default: Determined by execution environment (project root, executable directory, or bundled directory).
