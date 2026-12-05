# ModelConfigManager (`src/ai/model_config_manager.py`)

This file manages the creation, loading, and saving of model configuration dictionaries, providing templates for various model types.

## Look here to
- How do I generate a default configuration for a specific model type like Gemini or Ollama?
- Where is the logic to load a model configuration from a JSON file path?
- What are the default parameters when creating a configuration for a Causal LM or GGUF model?
- How can I save a generated configuration dictionary to disk?

## Not here
- The specific definitions of `ModelType` are in [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The utility function `func.debug` is defined in [ai/functions.md](/ai/functions.md).
- Text formatting utilities are in [ai/color.md](/ai/color.md).

## How it works
### Generating a default config
1. Call `ModelConfigManager.generate_default_config(model_name, model_type)`.
2. The method looks up the appropriate generator function based on `model_type` within the `generators` dictionary.
3. If a generator exists, it calls the specific private method (e.g., `_generate_ollama_config`) passing `model_name` to receive the configuration dictionary.
4. If no generator is found for the `model_type`, a `ValueError` is raised.

### Loading a configuration file
1. Call `ModelConfigManager.load_config(filepath)`.
2. It first checks if `filepath` exists using `os.path.exists`. If not, it raises `FileNotFoundError` after logging via `func.debug`.
3. It attempts to open and parse the file using `json.load(f)`.
4. If `json.JSONDecodeError` occurs during parsing, it is caught, logged via `func.debug`, and re-raised.
5. Any other exception during file loading is caught and re-raised.

### Saving a configuration file
1. Call `ModelConfigManager.save_config(config, filepath)`.
2. It opens `filepath` in write mode (`'w'`).
3. It serializes the input `config` dictionary to JSON using `json.dump` with an indent of 2.
4. If an exception occurs during writing, it is caught, logged via `print`, and re-raised.

## Changing it
### Altering default properties for a specific model type
1. Locate the relevant private generation method (e.g., `_generate_causal_lm_config`).
2. Modify the values within the returned dictionary's `"model_properties"` section.
3. No other files need modification unless the change affects the structure expected by consumers of the configuration.

### Adding support for a new model type
1. Define a new private generation method (e.g., `_generate_new_model_config(model_name)`).
2. Populate this method with the desired default configuration structure.
3. Update the `generators` dictionary inside `ModelConfigManager.generate_default_config` to map the new `ModelType` enum value to the new generation method.

## Contracts & pitfalls
- The `load_config` method strictly requires the input `filepath` to point to a valid JSON file; otherwise, it raises specific errors.
- The `generate_default_config` method relies entirely on `ModelType` being correctly defined in [ai/entities/model_enums.md](/ai/entities/model_enums.md) to avoid a `ValueError`.
- Configuration dictionaries must adhere to the structure expected by downstream consumers (e.g., presence of `"model_properties"`).
- `save_config` prints an `INFO` message upon success, which might need to be suppressed or redirected if used in silent batch operations.

## Configuration
No configuration.
