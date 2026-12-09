# ModelConfigManager (`src/ai/model_config_manager.py`)

This file is responsible for generating, loading, and saving standardized JSON configuration dictionaries for various AI model types.

## Look here to
- How do I generate a default configuration for a specific model type like Gemini or Ollama?
- Where is the logic to read an existing model configuration from a JSON file?
- How can I save a generated configuration dictionary to disk?
- What are the default properties for a GGUF model configuration?
- Which model types are supported for configuration generation?

## Not here
- The definition of `ModelType` enum values: see [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The implementation details of debugging output: see [ai/functions.md](/ai/functions.md).
- Text formatting utilities: see [ai/color.md](/ai/color.md).

## How it works
### Generating a default configuration
1. Call `ModelConfigManager.generate_default_config(model_name, model_type)`.
2. The method looks up the appropriate private generator function (e.g., `_generate_ollama_config`) using the `ModelType` enum in the `generators` dictionary.
3. If no generator is found for the `model_type`, a `ValueError` is raised.
4. The selected generator function is called with `model_name` to return the configuration dictionary.

### Loading a configuration file
1. Call `ModelConfigManager.load_config(filepath)`.
2. It checks if `filepath` exists using `os.path.exists`. If not, it raises `FileNotFoundError` after logging a debug error via `func.debug`.
3. It attempts to open and parse the file using `json.load(f)`.
4. If `json.JSONDecodeError` occurs, it logs a debug error and re-raises the decoding error.
5. Any other exception during file loading is caught and re-raised.

### Saving a configuration file
1. Call `ModelConfigManager.save_config(config, filepath)`.
2. It opens `filepath` in write mode (`'w'`).
3. It serializes the input `config` dictionary to JSON using `json.dump` with an indent of 2.
4. It prints an INFO message upon success or raises an error upon failure.

## Changing it
### Adding a new model type configuration
1. Define a new private generator method (e.g., `_generate_new_model_config(model_name)`).
2. Implement the specific default configuration dictionary structure within this new method.
3. Update the `generators` dictionary inside `generate_default_config` to map the new `ModelType` to the new generator method.

### Modifying default properties for an existing type
1. Locate the specific private generator method corresponding to the model type (e.g., `_generate_causal_lm_config`).
2. Adjust the values within the `model_properties` dictionary returned by that method.

## Contracts & pitfalls
- `load_config` requires the input `filepath` to point to a valid, existing JSON file.
- `load_config` will raise `json.JSONDecodeError` if the file content is malformed JSON.
- `generate_default_config` requires a valid `ModelType` enum member; otherwise, it raises `ValueError`.
- `save_config` relies on standard file system write permissions for the target `filepath`.

## Configuration
No configuration.
