# Local-first resolution of Hugging Face models (`ai/core/hf_cache.py`)

This file manages the logic for resolving Hugging Face model identifiers to either a local file path, a cached snapshot path, or a remote identifier, prioritizing local access to avoid network calls.

## Look here to
- determine if a model ID points to a local directory on disk
- find the absolute path of a complete cached snapshot for a given model ID
- understand the conditions under which `ModelNotCachedError` is raised
- implement the retry logic when loading a cached snapshot fails
- check if offline mode is active based on environment variables
- see how candidate cache directories are constructed from environment variables

## Not here
- The specific implementation of the `loader` callable passed to `load_pretrained` (it is an external dependency).
- The definition of `ai.functions` or its logging/debugging methods ([ai/functions.md](/ai/functions.md)).
- The structure of the model repository folders (though `repo_folder_names` helps define them).

## How it works
### Resolving a model ID or path
1. Check if `model_id_or_path` exists directly on disk (`direct.exists()`). If true, return `ResolvedModel` with `SOURCE_PATH`.
2. If not local, call `find_local_snapshot` across all configured cache directories to locate a complete snapshot.
3. If a snapshot is found, return `ResolvedModel` with `SOURCE_CACHE`.
4. If no local copy is found and `offline_forced()` is true, raise `ModelNotCachedError`.
5. Otherwise (no local copy, network allowed), return `ResolvedModel` with `SOURCE_REMOTE`.

### Loading a pretrained model
1. If `local_files_only` is explicitly set in `kwargs`, call `find_local_snapshot` and load using `local_files_only=True`.
2. Otherwise, call `resolve_model` to get the `ResolvedModel`.
3. Attempt to load using the resolved path and `local_files_only` flag.
4. If an `OSError` occurs and the source is not `SOURCE_CACHE` or offline mode is active, re-raise the error.
5. If an `OSError` occurs and the source is `SOURCE_CACHE` (and network is allowed), log a message and retry the load using `local_files_only=False`.

## Changing it
### Modifying cache directory discovery
1. Update the logic within `hub_cache_dirs` to include new environment variables or paths.
2. Ensure any new paths are correctly expanded using `path.expanduser()`.

### Changing snapshot validation criteria
1. Modify `is_complete_snapshot` to change the default requirements (e.g., changing the required files for a non-specified snapshot).
2. If changing the default, ensure the fallback logic for `required_files is None` remains sound.

### Altering model ID to folder name mapping
1. Adjust the logic in `repo_folder_names` to support new conventions for how `model_id` maps to cache folder names.

## Contracts & pitfalls
- `ModelNotCachedError` is raised if offline mode is forced and no local copy is found.
- `is_complete_snapshot` requires `config.json` plus complete weights (or all specified `required_files`) to be present for a snapshot to be considered usable offline.
- `_has_weights` relies on parsing `index_file.read_text()` successfully; failure results in `False`.
- `load_pretrained` retries only once against the hub if the cached snapshot fails to load and network access is permitted.
- The order of checking cache directories in `hub_cache_dirs` dictates precedence.

## Configuration
No configuration.
