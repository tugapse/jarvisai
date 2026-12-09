# PromptManager (`src/ai/modules/server/services/prompt_manager.py`)

This file manages the lifecycle (list, read, create, update, delete) of prompt files, prioritizing user-specific overrides over system defaults.

## Look here to
- How to ensure a prompt path cannot escape the designated root directories.
- Where to find the logic for determining the correct lookup order (user vs. system).
- How to implement a change that reverts a prompt to its system default after deletion.
- What the `has_default` flag in `list_prompts` signifies for a prompt entry.

## Not here
- The definition of the prompt content itself (it is read as text).
- The logic for how system defaults are rewritten from templates on startup (this is external to this manager).
- The specific implementation of logging callbacks (only the interface is used).

## How it works
### Loading a prompt
1. `load_prompt` calls `_existing` to find all folders containing the `prompt_path`.
2. If no files are found, `PromptNotFoundError` is raised.
3. The path is selected: first from the "user" folder if present, otherwise from the "system" folder.
4. The content is read using `path.read_text(encoding="utf-8")`.

### Listing prompts
1. `list_prompts` iterates over folders in reverse lookup order (`reversed(self._folders())`).
2. For each folder, it recursively globs for `*.md` files, skipping any in a "backup" subdirectory.
3. Entries are collected into `entries`, keyed by the path without the suffix.
4. The `has_default` flag is set to true if the current entry is from "user" and a corresponding entry exists in the "system" folder.
5. The final list is sorted by name.

### Saving/Updating a prompt
1. `save_prompt` resolves the target path using `_resolve_prompt_path`, which targets the `write_dir` (user or system).
2. It creates necessary parent directories.
3. Content is written to a temporary file (`.tmp`).
4. `os.replace` atomically moves the temporary file to the final path.

### Deleting a prompt
1. `delete_prompt` uses `_existing` to check for both user and system copies.
2. If `user_dir` is set and no "user" copy exists, `PromptConflictError` is raised.
3. The file at the determined path is unlinked.
4. It returns `{"reverted": True}` if both "system" and "user" copies existed before deletion.

## Changing it
### Changing the lookup order
1. Modify the logic within `_folders` to change the sequence of `(source, folder)` tuples returned.
2. Update any calling code that relies on the order of iteration in `list_prompts` or `load_prompt`.

### Restricting path resolution
1. Modify `_resolve_in` to change the validation logic (e.g., changing the check for `..` or the parent check).
2. Ensure that any calling code that relies on the strictness of `InvalidPathError` is updated if the validation is relaxed.

## Contracts & pitfalls
- The "user" folder always takes precedence over the "system" folder during loading.
- Writing always targets the `write_dir` (`self.user_dir` if set, else `self.root_dir`).
- Deleting a prompt that only exists in the system folder (when `user_dir` is set) raises `PromptConflictError`.
- Paths provided to methods must be relative to the root directories, without the `.md` suffix.
- The `list_prompts` method relies on the `entries` dictionary structure to correctly calculate `has_default`.

## Configuration
No configuration.
