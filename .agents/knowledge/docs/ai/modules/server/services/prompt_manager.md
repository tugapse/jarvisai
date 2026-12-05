# PromptManager (`src/ai/modules/server/services/prompt_manager.py`)

This file manages the lifecycle (listing, loading, saving, deleting) of prompt files within a strictly controlled root directory, preventing directory traversal attacks.

## Look here to
- How to ensure a requested prompt path does not escape the root prompt directory
- Where to find the method to list all available prompts, optionally filtered by sub-folder
- How to implement a custom logger for prompt file operations
- What exceptions to catch when a prompt file is missing or inaccessible
- How to save or overwrite a prompt file using a path string

## Not here
- The definition of the base exception class `PromptError` (it is defined here but is a base type)
- The implementation details of the logger callback (it is passed in via `__init__`)

## How it works
### Loading a prompt
1. Call `load_prompt(prompt_path)` which first calls `_resolve_prompt_path(prompt_path)`.
2. `_resolve_prompt_path` checks for '..' components and verifies the resolved path starts within `self.root_dir`, raising `InvalidPathError` if validation fails.
3. If the resolved path exists, the file is read using `open(..., "r", encoding="utf-8")` and returned.
4. If the path does not exist, `PromptNotFoundError` is raised.

### Saving or Overwriting a prompt
1. Call `save_prompt(prompt_path, content)` which calls `_resolve_prompt_path(prompt_path)` to get the safe path.
2. The parent directory of the resolved path is created if it doesn't exist using `resolved_file_path.parent.mkdir(parents=True, exist_ok=True)`.
3. The content is written to the file using `open(..., "w", encoding="utf-8")`.

### Listing prompts
1. Call `list_prompts(sub_folder)`.
2. If `sub_folder` is provided, `search_root_dir` is calculated, and an `InvalidPathError` is raised if the resulting directory is outside the root scope.
3. The function uses `search_root_dir.rglob("*.md")` to find all Markdown files recursively.
4. For each file, its relative path, stem, and modification time are collected into a dictionary.
5. The list is sorted by name before being returned.

## Changing it
### Modifying path validation logic
1. Modify the logic inside `_resolve_prompt_path` to change how directory traversal is detected (e.g., change the check for `..` or the `startswith` check).
2. Ensure that any calling code relying on the strict path enforcement is updated if the validation rules change.

### Changing how prompts are listed
1. Modify `list_prompts` to change the glob pattern (e.g., from `*.md` to `*.txt`).
2. If filtering logic is changed, ensure the path validation logic in `list_prompts` remains consistent with `_resolve_prompt_path`.

## Contracts & pitfalls
- The `_resolve_prompt_path` method strictly enforces that any resolved path must start with `self.root_dir`. Violating this results in `InvalidPathError`.
- All file operations (`load_prompt`, `save_prompt`, `delete_prompt`) rely on `_resolve_prompt_path` to guarantee the operation stays within the designated root directory.
- `list_prompts` returns paths relative to the root directory, without the `.md` extension.
- The `_log` method suppresses exceptions during logging to ensure it does not interrupt the main flow.

## Configuration
No configuration.
