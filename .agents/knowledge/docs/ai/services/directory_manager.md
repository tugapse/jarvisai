# DirectoryManager (`src/ai/services/directory_manager.py`)

This file manages the creation and retrieval of all necessary system and user directories required for the AI application, ensuring paths for logs, templates, tools, and configurations exist before use.

## Look here to
- determine the correct root directory when both user and legacy structures might exist
- ensure the user's tools directory is available for writing
- find the path for system-specific prompt templates
- locate the process ID (PID) directory based on environment variables or user ID
- check if the main user directory needs to be created
- get the path for system logs or system configuration files

## Not here
- The definition of the application root directory: handled by `ai.functions.get_root_directory()` ([ai/functions.md]).
- The definition of color constants: provided by `ai.color.Color` ([ai/color.md]).
- The logic for task/tool/pipeline existence checks: these are performed within `get_user_directory()` using `os.path.exists()`.

## How it works
### Initializing Paths
1. `DirectoryManager.__init__` calls `func.get_root_directory()` to establish `self.root_directory`.
2. It then constructs `self.system_directory` and `self.user_directory` based on this root.

### Resolving User Directory Location
1. `get_user_directory` first checks if any markers (`task`, `tools`, `pipelines`) exist in `self.root_directory`. If so, it returns `self.root_directory`.
2. If not, it checks if `self.user_directory` exists and if any markers exist in the `self.legacy_user_directory`. If so, it returns `self.legacy_user_directory`.
3. Otherwise, it returns `self.user_directory`.

### Creating Specific Directories
1. Methods like `get_user_tools_directory`, `get_user_pipelines_directory`, etc., check if the target directory exists using `os.path.exists()`.
2. If it does not exist, `os.makedirs()` is called, and `func.debug()` is used to log creation via `Color.GREEN`.

### Resolving Prompt File Path
1. `resolve_prompt_file` iterates through two potential base paths: `self.user_directory/system-prompt` and `self.get_system_prompts_templates_directory()`.
2. For each base, it constructs the full path and checks if `os.path.isfile(path)` is true; the first match is returned.
3. If no file is found in either location, `None` is returned.

## Changing it
### Changing the User Directory Fallback Logic
1. Modify the list of `root_markers` or `legacy_markers` within `get_user_directory` to include or exclude specific subdirectories for path resolution.
2. If the fallback logic needs to change, ensure that any calling code relying on the returned path is updated to handle the new default behavior.

### Altering PID Directory Creation
1. Modify the logic within `get_pid_directory` to change the default fallback directory when `XDG_RUNTIME_DIR` is unavailable (e.g., changing `tempfile.gettempdir()` usage).
2. Ensure the `mode=0o700` permission is appropriate for the new directory structure.

## Contracts & pitfalls
- `get_user_directory` relies on the presence of specific marker directories (`task`, `tools`, `pipelines`) within the root to determine the active structure.
- `get_pid_directory` assumes `os.getuid()` or `os.environ.get("USERNAME")` is available for user identification when `XDG_RUNTIME_DIR` is missing.
- Directory creation methods (`get_user_tools_directory`, etc.) implicitly create the directory if it doesn't exist; they do not handle overwriting existing content.
- `resolve_prompt_file` prioritizes the user-specific prompt directory over the system-wide one.

## Configuration
No configuration.
