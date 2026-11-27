## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ProgramConfig | /ai/config.py |

This component is responsible for managing the entire application configuration state. It centralizes the loading, storage, and retrieval of all operational settings, ensuring that the application can run consistently whether it is using hardcoded defaults, user-specific settings from a JSON file, or environment variables.

It acts as the primary configuration service for the application, providing a global, thread-safe access point via the `ProgramConfig.get_current()` class method. It handles complex initialization tasks such as determining the correct user directory, copying default templates, and performing one-time configuration migrations to ensure backward compatibility across different versions of the software.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ProgramSetting` | Enum | Defines all possible configuration keys used throughout the program, such as `ROOT_DIRECTORY`, `PATHS_LOGS`, and `VOICE_ENABLED`. |
| `ProgramConfig` | Class | Manages the application's configuration settings. |
| `ProgramConfig.get_current()` | Method | Retrieves the currently loaded configuration instance. Raises `RuntimeError` if not initialized. |
| `ProgramConfig.load_predefined_config(args)` | Method | Loads the configuration, prioritizing user settings over defaults, and sets up required paths. |
| `ProgramConfig.save(filename: str)` | Method | Saves the current configuration dictionary to the specified JSON file. |
| `ProgramConfig.get(key: ProgramSetting, default: Any = None)` | Method | Retrieves a configuration value based on the provided `ProgramSetting` key. |
| `ProgramConfig.set(key: ProgramSetting, value: Any)` | Method | Sets or updates a configuration value in the internal configuration dictionary. |
| `ProgramConfig.load(args=None)` | Class Method | The primary entry point for configuration loading. Initializes and returns the fully loaded `ProgramConfig` instance. |

## 3. Implementation Details & Side Effects
- **Core Logic:** Configuration loading follows a strict hierarchy: defaults are established, user-specific settings are loaded from `config.json` (after template synchronization), and then the configuration is finalized. The `_migrate_defaults` method handles schema evolution by checking a version marker (`DEFAULTS_MIGRATION`) and applying necessary structural changes to the loaded dictionary. Path resolution relies heavily on `os.path` and `pathlib` to correctly locate user and system directories relative to the execution context.
- **Side Effects:** Reads and writes to the filesystem (reading/writing `config.json`, copying template directories via `shutil.copytree`, and ensuring directory existence via `os.makedirs`). It also interacts with the `logging` module.
- **Error Handling:** Catches exceptions during file I/O (saving/loading) and logs them. `get_current()` explicitly raises a `RuntimeError` if `load()` has not been called first.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_ASSISTANT_DIRECTORY` — Determines the root directory for user configuration if not explicitly set. Defaults to `~/Ai`.

**Module Dependencies:**
- **Standard/External:** `enum`, `json`, `logging`, `os`, `shutil`, `pathlib`, `typing`.
- **Internal:** `ai.template_sync` (imported within `sync_system_templates`).