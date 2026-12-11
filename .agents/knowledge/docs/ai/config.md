# ProgramConfig (`src/ai/config.py`)

This file manages the application's configuration state, handling loading settings from user JSON files, applying defaults, and ensuring necessary directory structures exist across the system.

## Look here to
- How to force a configuration overwrite when running the application
- Where to find the default paths for logs, workspaces, and databases
- How to ensure a specific path (like `PATHS_LOGS`) is created in the root directory
- What the initial default values are for `MODEL_CONFIG_NAME` or `SYSTEM_PROMPT_FILE`
- How to programmatically add a new setting key to the user's `config.json` file
- How to apply a one-time configuration migration (e.g., for `VECTOR_MEMORY_ENABLED`)

## Not here
- The specific logic for syncing system templates is in [ai/template_sync.md](/ai/template_sync.md).
- The global entry point for configuration access is via `ProgramConfig.get_current()`.
- The structure of the command-line arguments object (`args`) is external to this file.

## How it works
### Loading Configuration
1. An instance of `ProgramConfig` is created.
2. `load_predefined_config(args)` is called:
    a. The application root directory is determined (defaulting to `~/Ai`).
    b. If `config.json` does not exist or `args.overwrite_config` is true, default templates are copied to the user directory, and system templates are synced via `ai.template_sync`.
    c. User settings are loaded from `config.json`.
    d. The in-memory configuration is set, and `ROOT_DIRECTORY` is set to the user directory.
    e. Essential paths (`PATHS_LOGS`, `PATHS_WORKSPACES`, `VECTOR_DB_PATH`) are ensured to exist.
    f. `_ensure_user_settings()` populates missing defaults.
    g. `_migrate_defaults()` runs; if it returns True, the configuration is marked for saving.
    h. If saving is required, `save(user_config_filename)` is called.

### Retrieving Configuration
1. `ProgramConfig.get_current()` is called to retrieve the initialized instance.
2. The requested setting is retrieved using `get(ProgramSetting.KEY, default)`, which checks the internal `self.config` dictionary.

## Changing it
### Changing the default root directory location
1. Modify the logic within `load_predefined_config` where `default_root` is determined, specifically where `os.environ.get("AI_ASSISTANT_DIRECTORY")` is checked.
2. Update the logic in `_ensure_path` if the path construction needs to change relative to the root.

### Adding a new configuration setting
1. Define a new member in the `ProgramSetting` Enum (e.g., `NEW_SETTING_KEY = "new_setting"`).
2. Update `_ensure_user_settings()` to provide a default value for this new setting if it is missing.
3. If the setting requires a specific directory, call `_ensure_path(ProgramSetting.NEW_SETTING_KEY, "new_subfolder")` within `load_predefined_config`.

## Contracts & pitfalls
- `ProgramConfig` must be initialized via `load()` before `get_current()` is called, or a `RuntimeError` will be raised.
- `add_missing_to_file` only modifies the external `config.json` file and does not update the in-memory `self.config`.
- `update_file` modifies the external `config.json` but does not update the in-memory `self.config`; callers must call `set()` afterward.
- The migration logic in `_migrate_defaults` relies on `DEFAULTS_MIGRATION` being an integer string in the config.

## Configuration
- `AI_ASSISTANT_DIRECTORY`: Controls the base directory for user configuration (default: `~/Ai`).
- `MODEL_CONFIG_NAME`: Controls the name of the model configuration file (default: `"default.json"`).
- `SYSTEM_PROMPT_FILE`: Controls the file name for the system prompt (default: `"default"`).
- `PRINT_MODE`: Controls the logging output mode (default: `"token"`).
- `HIL_TOOLS`: Controls the list of enabled High-Interaction Layer tools (default: `["execute_command", "write_file", "patch_file", "delete_file"]`).
- `VECTOR_MEMORY_ENABLED`: Controls whether vector memory is active (default: `False` after migration).
- `DEFAULTS_MIGRATION`: Internal setting tracking the last applied migration version (default: `0`).
