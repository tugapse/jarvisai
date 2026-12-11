# Model Management (`src/ai/cli/models.py`)

This file handles the command-line interface (CLI) logic for listing, generating, loading, and unloading model configurations, both locally and on a remote JARVIS server.

## Look here to
- How do I list all available model configurations, prioritizing user-defined ones?
- Where is the logic to create a new default model configuration file?
- How do I force a model swap or prevent waiting when loading a model on the JARVIS server?
- What are the specific CLI arguments for checking the status of the JARVIS server?
- How is the model configuration path structure determined (user vs. system)?

## Not here
- The definition of model types: found in [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The core logic for saving or reading configuration files: handled by [ai/model_config_manager.md](/ai/model_config_manager.md).
- The definition of the JARVIS server control interface: found in [ai/services/server_control.md](/ai/services/server_control.md).

## How it works
### Listing Models
1. `list_models` is called when `list_models=True`.
2. It retrieves configuration folders (`[user, system]`) using `ModelOrchestrator.config_folders()`.
3. It iterates through folders, walking directories to find `.json` files.
4. It reads each file, extracts metadata, and checks if the model name has already been seen (`seen` set) to determine if it is "hidden by user/models".
5. It prints the results, prioritizing user models over system models.

### Generating a Config
1. `generate_config` is called if `args.generate_config` is present.
2. It validates that `args.model_type` is provided.
3. It determines the target path in the user models directory using `directory_manager.get_user_models_directory()`.
4. It checks for existing files and respects the `--force` flag.
5. It calls `ModelConfigManager.generate_default_config` and then `ModelConfigManager.save_config`.

### Server Status/Load/Unload
1. `server_command` is the entry point, triggered if `model_status`, `load_model`, or `unload_model` flags are set.
2. It finds the relevant server control instance using `ServerControl.find(args.server_target)`.
3. If `model_status` is true, `_print_status` is called to report server health.
4. If `load_model` is true, `control.load` is called, respecting the `args.on_busy` setting ("force" or "fail").
5. If `unload_model` is true, `control.unload` is called.

## Changing it
### Changing Model Listing Logic
1. Modify `list_models` to change the order of iteration (e.g., swap `labels` list).
2. Adjust the logic within `list_models` to change how "hidden" status is determined or displayed.

### Modifying Config Generation Defaults
1. Update `ModelConfigManager.generate_default_config` (in [ai/model_config_manager.md](/ai/model_config_manager.md)) to change the default structure.
2. Ensure `ModelType` enum values in [ai/entities/model_enums.md](/ai/entities/model_enums.md) match expected inputs.

### Altering Server Load Behavior
1. Modify the logic inside `server_command` to change how `args.on_busy` maps to the `control.load` call.
2. Update the `DEFAULTS` dictionary in this file if new server options are introduced.

## Contracts & pitfalls
- Model configurations are loaded with user models taking precedence over system models.
- The `list_models` function relies on `os.walk` and `os.path.relpath` to correctly map file paths to display keys.
- When generating a config, if the file exists and `--force` is not used, the process exits with status 1.
- Server commands rely on `ServerControl.find()` successfully locating a server matching `args.server_target`.
- The `on_busy` argument for loading models defaults to "wait" if not specified.

## Configuration
No configuration.
