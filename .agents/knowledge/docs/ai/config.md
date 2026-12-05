# ProgramConfig (`src/ai/config.py`)

This file manages the application's configuration state, handling loading settings from user JSON files, applying defaults, and ensuring necessary directory structures exist across the system.

## Look here to
- How do I force a configuration overwrite during startup?
- Where are the default paths for logs, workspaces, and databases set?
- What are the available configuration keys (like `AGENT_RESPONSE_FORMAT` or `VOICE_ENABLED`)?
- How can I programmatically add a new setting to the user's `config.json` file?
- Which settings control the behavior of the knowledge module (e.g., `KNOWLEDGE_AUTO_UPDATE`)?

## Not here
- The specific logic for syncing system templates is in [ai/template_sync.md](/ai/template_sync.md).
- The overall application initialization flow is managed in [__init__.md](/__init__.md).
- The core agent execution logic that consumes these settings is not defined here.

## How it works
### Loading Configuration
1. `ProgramConfig.load(args)` is called, creating a new `ProgramConfig` instance.
2. `config.load_predefined_config(args)` runs:
    a. It determines the user directory based on `AI_ASSISTANT_DIRECTORY` or `~/Ai`.
    b. It checks if `config.json` exists or if `args.overwrite_config` is true; if so, it copies default templates via `copy_templates_to_user_dir`.
    c. It calls `sync_system_templates` to update system templates in the user directory.
    d. It loads existing user settings into `self.config` via `__load_to_dict`.
    e. It sets `ROOT_DIRECTORY` and defaults `PRINT_MODE` to "token".
    f. It calls `_ensure_path` for logs, workspaces, and vector databases.
    g. It calls `_ensure_user_settings` to populate missing defaults.
    h. It runs `_migrate_defaults()` to handle version 1 migrations.
    i. If any changes occurred (`need_save` is True), it calls `save(user_config_filename)`.
3. The initialized config is set as the global state via `cls._current = config`.

### Retrieving Settings
1. `ProgramConfig.get_current()` retrieves the singleton instance.
2. `get(key, default)` is called on the instance to retrieve a value from `self.config` using the `ProgramSetting` enum key.

## Changing it
### Modifying Default Settings
1. Update the `ProgramSetting` Enum in `src/ai/config.py` to add a new key.
2. In `_ensure_user_settings()`, add a check to set a sensible default for the new key if it is `None`.
3. If the new setting requires a default file or path, use `_ensure_path()` or `copy_templates_to_user_dir()` logic during `load_predefined_config`.

### Changing Template Copy Behavior
1. Modify `RUNTIME_TEMPLATE_DIRS` in `src/ai/config.py` to exclude or include specific directories during template copying.
2. If the exclusion logic needs refinement, modify the `_runtime_dirs_ignore` static method.

## Contracts & pitfalls
- `ProgramConfig` relies on `load()` being called before any other method (like `get_current()`) is invoked, otherwise a `RuntimeError` is raised.
- `add_missing_to_file` only writes to the user's `config.json` and does not modify the in-memory `self.config` instance.
- The migration logic in `_migrate_defaults` is a one-time process; setting `DEFAULTS_MIGRATION` to 1 prevents future migrations.
- `copy_templates_to_user_dir` skips copying any directory listed in `RUNTIME_TEMPLATE_DIRS`.

## Configuration
- AI_ASSISTANT_DIRECTORY: Controls the base directory for user configuration (default: `~/Ai`).
- MODEL_CONFIG_NAME: Controls the name of the model configuration file (default: "default.json").
- SYSTEM_PROMPT_FILE: Controls the name of the system prompt file (default: "default").
- PRINT_MODE: Controls how output is displayed (default: "token").
- VOICE_ENABLED: Boolean flag to enable voice input (default: False).
- AGENT_THOUGHT: Boolean flag to enable agent thinking display (default: False).
- HIL_TOOLS: List of enabled tool categories (default: ["execute_command", "write_file", "patch_file", "delete_file"]).
- VECTOR_MEMORY_ENABLED: Boolean flag to enable long-term memory (default: None, migrated to default behavior).
- KNOWLEDGE_ENABLED: Boolean flag to enable the knowledge module (default: True).
- SERVER_HOST: Controls the host address for the local server (default: None).
- SERVER_PORT: Controls the port for the local server (default: None).
