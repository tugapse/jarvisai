# Models Component (`src/ai/cli/models.py`)

This file manages the command-line interface (CLI) commands related to model configurations, including listing available models, generating new configurations, and controlling models on a local JARVIS server.

## Look here to
- How do I list all available model configurations, prioritizing user-defined ones?
- How do I generate a new model configuration file for a specific provider type?
- How do I check the status of models loaded on a remote or local JARVIS server?
- Where is the logic to force a model swap or fail if a model is busy when loading?
- How are legacy CLI flags mapped to the modern `ai models` commands?

## Not here
- The definition of available model types: see [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The logic for saving or loading model configurations: see [ai/model_config_manager.md](/ai/model_config_manager.md).
- The core logic for listing models from user/system directories: see [ai/services/model_orchestrator.md](/ai/services/model_orchestrator.md).
- The implementation details of server communication: see [ai/services/server_control.md](/ai/services/server_control.md).

## How it works
### CLI Command Registration
1. `register` is called to set up the `models` command structure.
2. `add_command` is used to define subcommands: `list`, `generate`, `status`, `load`, and `unload`.
3. `add_actions` attaches default settings (like `list_models=True`) to the respective commands.
4. `_add_server_option` is used to attach the `--server` argument to `status`, `load`, and `unload` commands.

### Listing Models (`list_models`)
1. `ModelOrchestrator.config_folders()` retrieves the configuration directories (`[user, system]`).
2. The code iterates through these folders, walking the directory structure (`os.walk`).
3. For each `.json` file, it reads the data and constructs a key based on its relative path.
4. It tracks seen keys to correctly mark models hidden by user configurations.
5. The output is printed sequentially, showing user models first, then system models.

### Generating a Config (`generate_config`)
1. Checks if `args.generate_config` and `args.model_type` are provided.
2. If a file exists and `args.force` is false, it errors out.
3. `directory_manager.get_user_models_directory()` determines the target path.
4. `ModelConfigManager.generate_default_config` creates the structure.
5. `ModelConfigManager.save_config` writes the configuration to the determined path.

### Server Control (`server_command`)
1. `ServerControl.find(args.server_target)` locates the target server instance.
2. If `args.model_status` is true, `_print_status` is called to display server health.
3. If `args.load_model` is true, `control.load` is called, using `args.on_busy` ("force" or "fail") to dictate behavior.
4. If `args.unload_model` is true, `control.unload` is called to free the model.

## Changing it
### Modifying Model Listing Logic
1. Adjust the logic within `list_models` to change how model paths are resolved or how hidden status is determined.
2. Ensure the `seen` set correctly captures all model names across both user and system folders if the precedence rule changes.
3. Verify that the output formatting using `Color` remains consistent with expectations.

### Changing Model Generation Defaults
1. Modify the call to `ModelConfigManager.generate_default_config` within `generate_config` to alter the structure of the generated JSON.
2. Update the error message logic in `generate_config` if the validation rules for `args.model_type` need refinement.
3. Ensure the path construction using `directory_manager.get_user_models_directory()` remains correct for the target OS.

## Contracts & pitfalls
- Model precedence: User models in `user/models/` always override system models in `system/models/` if they share the same name.
- `list_models` relies on `os.walk` and assumes JSON files are the only relevant artifacts in the model directories.
- `generate_config` requires `args.model_type` to be a valid value from `ModelType` enum, otherwise it errors.
- Server commands rely on `ServerControl.find` successfully locating a server matching `args.server_target`.
- The `on_busy` argument for loading models dictates strict behavior: "force" cancels current activity, "fail" aborts the load if busy.

## Configuration
No configuration.
