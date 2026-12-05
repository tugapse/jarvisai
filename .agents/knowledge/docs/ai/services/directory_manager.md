# DirectoryManager (`src/ai/services/directory_manager.py`)

This class is responsible for calculating and ensuring the existence of all necessary file system directories for the AI application, separating paths for system, user, and legacy data.

## Look here to
- determine the correct root directory path used by the application
- find the path for user-specific tools, pipelines, or models
- understand the logic for choosing between the active root directory and the legacy user directory
- locate the system-specific directories like logs or templates
- find the path for process ID (PID) storage, considering environment variables
- see how system configuration and user configuration directories are created

## Not here
- The definition of the root directory: provided by `ai/functions.py` ([ai/functions.md]).
- Color definitions used in logging: provided by `ai/color.py` ([ai/color.md]).
- The specific logic for getting the root directory: provided by `ai/functions.py` ([ai/functions.md]).

## How it works
### Initialization Flow
1. `DirectoryManager.__init__` calls `func.get_root_directory()` to establish `self.root_directory`.
2. It then constructs `self.system_directory` (under root/system), `self.user_directory` (under root/user), and `self.legacy_user_directory` (set to root).

### Resolving User Directory Path
1. `get_user_directory` checks if any markers (`task`, `tools`, `pipelines`) exist in `self.root_directory`. If so, it returns `self.root_directory`.
2. If not, it checks if `self.user_directory` exists and if any markers exist in `self.legacy_user_directory`. If so, it returns `self.legacy_user_directory`.
3. Otherwise, it returns `self.user_directory`.

### Directory Creation Flows
1. Most getter methods (e.g., `get_user_tools_directory`, `get_system_logs_directory`) check if the target directory exists using `os.path.exists()`.
2. If it does not exist, `os.makedirs()` is called to create it, and `func.debug()` is used to log the creation event using `Color.GREEN`.
3. `get_pid_directory` checks for the `XDG_RUNTIME_DIR` environment variable; if present and valid, it uses that path; otherwise, it falls back to a private directory within `tempfile.gettempdir()`.

### Prompt File Resolution Flow
1. `resolve_prompt_file` iterates through two potential base paths: `self.user_directory/system-prompt` and `self.get_system_prompts_templates_directory()`.
2. For each base, it constructs the full path using the input `prompt_file`.
3. If `os.path.isfile(path)` is true for any path, that path is returned; otherwise, `None` is returned.

## Changing it
### Modifying the User Directory Fallback Logic
1. Modify the marker list within `get_user_directory` to include new directories that should trigger the use of `self.root_directory`.
2. Update the corresponding checks in `get_user_directory` to reflect the new criteria.
3. If the fallback logic needs to check a new location, implement a new getter method following the pattern of `get_user_tools_directory`.

### Adding a New System Directory
1. Define the desired subdirectory path relative to `self.system_directory`.
2. Implement a new getter method (e.g., `get_system_new_directory`) that joins the path and uses `os.makedirs()` with `func.debug()` upon creation.
3. Update any calling code that relies on this new directory to use the new getter.

## Contracts & pitfalls
- `get_user_directory`: The logic relies on the presence of specific marker subdirectories (`task`, `tools`, `pipelines`) to determine the active data location.
- `get_pid_directory`: If `XDG_RUNTIME_DIR` is not set or is not a directory, the fallback uses `tempfile.gettempdir()` and relies on `os.getuid()` or `os.environ.get("USERNAME")` for owner identification.
- Directory creation methods rely on `func.debug()` to log creation; if this function or color handling changes, logging behavior will change.
- `resolve_prompt_file` prioritizes the user directory over the system directory.

## Configuration
No configuration.
