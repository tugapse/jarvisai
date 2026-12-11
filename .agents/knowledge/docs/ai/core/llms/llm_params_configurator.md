# LLMParamsConfigurator (`src/ai/core/llms/llm_params_configurator.py`)

This file manages and transforms a set of common LLM generation parameters into formats compatible with specific model ecosystems like Hugging Face or GGUF.

## Look here to
- How do I map a generic parameter like `max_tokens` to the specific name required by Hugging Face?
- What are the default values for LLM generation settings like `temperature` or `top_p`?
- How can I ensure the input parameters are valid for a specific `model_type` before passing them to an LLM?
- Where are the supported model types ('huggingface', 'gguf') defined for parameter mapping?

## Not here
- The actual implementation of LLM generation or model loading is handled elsewhere.
- The definition of the core LLM parameters is only a set of defaults; the actual behavior relies on the downstream model loader.

## How it works
### Preparing parameters for a specific model type
1. The process starts by calling `prepare_llm_params(model_type, user_params)`.
2. It first checks if `model_type` exists in `self.model_param_compatibility`; if not, it raises a `ValueError`.
3. It iterates through every `user_param_name` and `user_param_value` in `user_params`.
4. It verifies if `user_param_name` is in `self.available_properties`.
5. If valid, it checks if `user_param_name` exists in the specific `param_map` for the `model_type`.
6. If both checks pass, the parameter is added to `prepared_params` using the `target_param_name` from the map.
7. If the parameter is known but not mapped for the `model_type`, a warning is printed, and it is ignored.
8. If the parameter is unknown, a warning is printed, and it is ignored.
9. The function returns the `prepared_params` dictionary.

## Changing it
### Adding support for a new model ecosystem (e.g., 'openai')
1. Add the new model type key (e.g., `"openai"`) to `self.model_param_compatibility`.
2. Define the mapping from internal common names to the target library's parameter names within the new entry.
3. Update the error message in `prepare_llm_params` to list the new supported type.

### Changing the default value for a common parameter
1. Modify the corresponding entry in `self.available_properties` within the `__init__` method.
2. Ensure this change aligns with the expected default behavior of the downstream model library.

## Contracts & pitfalls
- Input `user_params` keys must match `self.available_properties` for the parameter to be considered.
- The mapping in `self.model_param_compatibility` dictates the final name used by the downstream library; if the mapping is incorrect, the LLM call will fail or use the wrong setting.
- The function relies on `print()` statements for warnings; these are not exceptions and do not halt execution.

## Configuration
No configuration.
