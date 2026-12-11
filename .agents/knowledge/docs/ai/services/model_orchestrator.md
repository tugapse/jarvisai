# ModelOrchestrator (`src/ai/services/model_orchestrator.py`)

This file manages the lifecycle, configuration loading, and instantiation of language models, acting as the central point for selecting and activating an LLM instance.

## Look here to
- How to find the correct model configuration file path, prioritizing user over system settings?
- What is the flow for loading a model when GPU memory is insufficient (`GpuMemoryError`)?
- How to force a model to load via a remote JARVIS server instead of locally?
- How to ensure the currently active model is properly shut down before loading a new one?
- Where can I find all available model configuration keys and their corresponding file paths?

## Not here
- The specific implementation details of loading a model instance: handled by [ai/services/engine_manager.py](/ai/services/engine_manager.md).
- The definition of model parameters: defined in [ai/core/llms/base_llm.py](/ai/core/llms/base_llm.md).
- The logic for GPU memory management: handled by [ai/services/gpu_advisor.py](/ai/services/gpu_advisor.md).
- The structure of available tools: managed by [ai/tools/tool_registry.py](/ai/tools/tool_registry.md).

## How it works
### Loading a model via configuration file
1. Check if `model_config_data` is provided; if so, use its `model_name` to set `model_config_name`.
2. If `model_config_data` is missing, attempt to find the config file using `find_config_file` or fall back to a system directory path.
3. Load configuration data using `EngineManager.load_config` or handle exceptions (exiting if `raise_errors` is False).
4. If `model_config_name` differs from `self.active_model_name`, call `self.llm.request_shutdown()` if an LLM is active.
5. If `use_server` is True, call `_load_via_server` to route to a remote server; if successful, set `self.llm` and return.
6. Otherwise, attempt to load the model using `EngineManager.load_model_instance`.
7. If `GpuMemoryError` occurs, check `gpu_fallback`: if True, use `GpuAdvisor.load_partial`; otherwise, if `raise_errors` is True, raise; otherwise, use `GpuAdvisor.resolve` and exit if no alternative is found.
8. If any other exception occurs, set `self.llm` to None and exit if `raise_errors` is False.
9. Upon successful loading, call `_init_model_params` and return the `BaseModel` instance.

### Loading a model via remote server
1. If `use_server` is True, attempt to find a route using `LocalServerFinder().route`.
2. If a route is found, configure the client using `client_config`.
3. Load the model instance using `EngineManager.load_model_instance` with the server configuration.
4. If any exception occurs during server interaction, log a warning and return None (forcing a local load attempt later).

## Changing it
### Changing configuration search priority
1. Modify `ModelOrchestrator.config_folders()` to change the order of directories returned by `DirectoryManager`.
2. Update the logic in `find_config_file` if the path validation rules need adjustment.

### Implementing GPU memory fallback logic
1. Modify the `except GpuMemoryError` block in `load`.
2. Adjust the conditions under which `GpuAdvisor` is instantiated or which method (`load_partial` vs `resolve`) is called based on `raise_errors` and `gpu_fallback`.
3. Ensure the `GpuAdvisor` initialization correctly receives the necessary context from `model_config_data`.

## Contracts & pitfalls
- `find_config_file` strictly rejects absolute paths or paths containing ".." to prevent directory traversal attacks.
- User model configurations take precedence over system model configurations when keys conflict (due to `list_config_files` iteration order).
- If `raise_errors` is False during a critical load failure, the system calls `sys.exit(1)` instead of propagating the exception.
- The `_init_model_params` method relies on `self.llm` having an `options` attribute that conforms to `ModelParams`.
- The `list_config_files` output key format must match what `find_config_file` expects (path relative to the models folder, using `/` as separator).

## Configuration
No configuration.
