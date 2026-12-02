## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| ProgramConfig | /src/ai/config.py |

This component is responsible for managing the entire application configuration state. It centralizes the loading, storage, and retrieval of all runtime settings, ensuring that the application operates with consistent parameters across different execution contexts. It defines a comprehensive set of possible configuration keys via the `ProgramSetting` enumeration.

The `ProgramConfig` class acts as the primary configuration service within the application architecture. It handles the complex logic of merging system defaults with user-specific settings stored in a JSON file, ensuring necessary directories are created, and managing configuration migrations. It interfaces with utility components like [ai/template_sync.md](/ai/template_sync.md) to synchronize system assets.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ProgramSetting` | Enum | Defines all possible configuration keys used throughout the program. |
| `ProgramConfig` | Class | Manages the application's configuration settings. |
| `ProgramConfig.get_current()` | Method | Retrieves the currently loaded configuration instance. |
| `ProgramConfig.load_predefined_config(args)` | Method | Loads the configuration, prioritizing user settings over defaults. |
| `ProgramConfig.add_missing_to_file(values)` | Method | Writes keys from `values` into the root config file if they are missing. |
| `ProgramConfig.save(filename)` | Method | Saves the current configuration dictionary to the specified JSON file. |
| `ProgramConfig.copy_skip_existing(src, dst, *, follow_symlinks)` | Method | Copies a file from source to destination, skipping the copy if the destination already exists. |
| `ProgramConfig.copy_templates_to_user_dir(user_dir)` | Method | Copies template directories and files from the application's asset folder to the user's configuration directory. |
| `ProgramConfig.sync_system_templates(user_dir)` | Method | Updates system templates in the user directory using [ai/template_sync.md](/ai/template_sync.md). |
| `ProgramConfig.get(key, default)` | Method | Retrieves a configuration value based on the provided ProgramSetting key. |
| `ProgramConfig.set(key, value)` | Method | Sets or updates a configuration value in the internal configuration dictionary. |
| `ProgramConfig.load(args)` | Class Method | The primary entry point for configuration loading. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The configuration loading process involves determining the user's configuration directory, checking for existing configuration files, copying default templates if necessary, loading user data, applying migrations (like the transition for `VECTOR_MEMORY_ENABLED`), and finally saving the merged state if changes occurred. The `get` and `set` methods provide simple dictionary-like access to the internal `self.config`.
- **Side Effects:** The code reads and writes to the filesystem (e.g., `config.json`, template directories) via `json.load`, `json.dump`, `shutil.copy2`, and `shutil.copytree`. It also interacts with the operating system environment via `os.environ.get`.
- **Error Handling:** The `load_predefined_config` method uses `try...except` blocks to handle file existence and JSON parsing errors. The `add_missing_to_file` method explicitly catches general exceptions during file writing and logs the failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `AI_ASSISTANT_DIRECTORY` — Specifies the root directory where the application configuration should reside. Defaults to `~/Ai`.

**Module Dependencies:**
- **Standard/External:** `enum`, `json`, `logging`, `os`, `shutil`, `pathlib`, `typing`
- **Internal:** [ai/template_sync.md](/ai/template_sync.md)
