# ModelConfigService (`src/ai/modules/server/services/model_configs.py`)

This file manages the lifecycle (read, validate, save, create, delete) of model configuration files, prioritizing user-defined settings over system defaults.

## Look here to
- how to validate a new model configuration structure before saving it
- where to find the path for a specific model configuration key (e.g., `chat/small`)
- how to check if a model configuration exists in either the user or system folders
- what happens when a user attempts to delete a system-only model configuration
- how to read a model configuration and determine if it overrides a system default

## Not here
- the definition of the model configuration structure itself (it is validated here)
- the logic for determining the specific user or system folders (see [ai/services/model_orchestrator.md](/ai/services/model_orchestrator.md))
- the HTTP status codes used in errors (defined in `ModelConfigError`)

## How it works
### Locating a Configuration
1. `locate(key)` calls `check_key(key)` to sanitize the input key.
2. It iterates through the folder order defined in `_folders()`: first the user folder, then the system folder.
3. For each folder, it constructs the full path using `_path(folder, key)`.
4. If `os.path.isfile(path)` is true, it returns the source ("user" or "system") and the path.
5. If no file is found after checking both, it returns `None`.

### Reading a Configuration
1. `read(key)` calls `check_key(key)` and then `locate(key)` to find the file.
2. If `locate` returns `None`, it raises `ModelConfigError(404)`.
3. It opens the file, loads the JSON content, and handles `OSError` or `ValueError` by raising `ModelConfigError(500)`.
4. It returns a dictionary containing the key, source, whether it has a default, and the content.

### Saving a Configuration
1. `save(key, content)` first calls `locate(key)` to ensure the model already exists.
2. It validates the `content` using `validate(content)`, collecting warnings.
3. It calls `_write()` to save the content to the user folder path derived from `_path(dict(_folders())["user"], key)`.
4. It returns the resulting metadata, including warnings.

### Creating a Configuration
1. `create(key, content)` first calls `locate(key)` to check for existence; raises `ModelConfigError(409)` if found.
2. It validates the `content` using `validate(content)`.
3. It calls `_write()` to save the content to the user folder path.
4. It returns the resulting metadata, noting `has_default` is False.

### Deleting a Configuration
1. `delete(key)` calls `locate(key)` to find the file and its source.
2. If the source is "system", it raises `ModelConfigError(409)` because system models cannot be deleted.
3. If the source is "user", it removes the file using `os.remove(path)`.
4. It returns metadata indicating if the deletion caused the system default to revert (`reverted`).

## Changing it
### Modifying the Model Key Validation Rules
1. Update the regular expression `SEGMENT_RE` in `check_key` if the allowed characters for model names need to change.
2. Review `check_key` to ensure the logic correctly handles path traversal attempts (`..`).
3. Test changes by calling `check_key` with various invalid strings.

### Altering the Folder Search Order
1. Modify the `_folders()` function to change the order of `("user", user)` and `("system", system)`.
2. Ensure that any downstream logic relying on the "user wins" principle is still correct after reordering.

### Changing Validation Logic for Model Properties
1. Modify the checks within `validate(content)` for specific properties (e.g., changing allowed types for `n_ctx`).
2. If adding a new required property, update the error message logic in `validate`.
3. Ensure the `jarvis` specific check in `validate` is updated if the Brain Server URL requirement changes.

## Contracts & pitfalls
- User configurations always override system configurations; the system default is only restored upon deletion of the user copy.
- `check_key` strictly enforces that keys must only contain lowercase letters, digits, `_`, `-`, `.`, and `/`. Absolute paths or `..` are rejected with a 400 error.
- Saving a system config results in a user copy that overrides the system default; deleting that user copy reverts to the system default.
- `delete(key)` will fail with a 409 error if the configuration exists only in the system folder.
- `_write` uses a temporary file (`.tmp`) and `os.replace` to ensure atomic writes, preventing half-written configurations.

## Configuration
No configuration.
