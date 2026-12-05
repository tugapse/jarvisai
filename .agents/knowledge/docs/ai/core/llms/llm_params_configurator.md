# LLMParamsConfigurator (`ai/core/llms/llm_params_configurator.py`)

This file manages and transforms a set of common LLM generation parameters into formats compatible with specific model ecosystems like Hugging Face or GGUF.

## Look here to
- How do I map a user-provided parameter to the correct name for a Hugging Face model?
- What are the default values for common LLM generation settings like `temperature` or `max_tokens`?
- How do I ensure the parameters I pass to a GGUF loader are correctly named?
- Where is the list of supported model types for parameter preparation?

## Not here
- The actual execution of the LLM generation process itself.
- The definition of the underlying LLM models or their specific library implementations.

## How it works
### Preparing parameters for a specific model type
1. The `prepare_llm_params` method is called with a `model_type` (e.g., 'huggingface', 'gguf') and `user_params`.
2. It first checks if the `model_type` is supported within `self.model_param_compatibility`. If not, a `ValueError` is raised.
3. It iterates through the `user_params`. For each parameter, it verifies the parameter exists in `self.available_properties`.
4. If valid, it checks if the parameter exists in the `param_map` for the given `model_type`.
5. If a mapping exists, the parameter is added to `prepared_params` using the target library's name.
6. If no mapping exists for a valid parameter, a warning is printed, and the parameter is ignored.
7. If the parameter is not in `self.available_properties`, a warning is printed, and it is ignored.
8. The final `prepared_params` dictionary, containing only mapped and valid parameters, is returned.

## Changing it
### Adding support for a new model ecosystem (e.g., 'openai')
1. Add a new key (e.g., `"openai"`) to `self.model_param_compatibility`.
2. Define the mapping from internal names to the target library's parameter names within the new entry.
3. Update the logic in `prepare_llm_params` if new validation steps are required for the new type.

### Changing default parameter values
1. Modify the values within the `self.available_properties` dictionary in `__init__`.
2. Ensure that any downstream consumers relying on these defaults are aware of the change.

## Contracts & pitfalls
- The `model_type` string must exactly match a key in `self.model_param_compatibility` ('huggingface' or 'gguf') to avoid a `ValueError`.
- Parameters passed in `user_params` must correspond to keys in `self.available_properties` to be considered for mapping.
- The mapping logic relies on the assumption that if a parameter is in `self.available_properties`, it is a valid concept for LLM generation.
- The code prints warnings for ignored parameters; these warnings are not exceptions and should be handled if silent failure is required.

## Configuration
No configuration.
