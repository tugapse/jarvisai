# Frontend Service (`src/ai/modules/server/services/frontend.py`)

This file determines which version of the web frontend to serve, prioritizing local directories, cached versions, bundled archives, and finally falling back to the API only.

## Look here to
- How to change the priority order of frontend sources (e.g., making `SERVER_FRONTEND_DIR` take precedence over the bundled archive).
- Where to modify the maximum number of cached frontend versions to keep (`KEEP_VERSIONS`).
- How to extract a new frontend version from a `frontend.tar.gz` file into the cache.
- How to check if a specific pinned frontend version is valid before serving it.

## Not here
- The definition of the system directory used for caching: handled by [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The specific structure or content of the frontend build: this file only reads the presence of `index.html`.
- The logic for how `ProgramSetting` values are loaded: handled by [ai/config.md](/ai/config.md).

## How it works
### Resolving Frontend Source
1. Check `SERVER_FRONTEND_DIR` (from `ProgramSetting`): If it exists and contains `index.html`, return this path and source "dir".
2. Attempt to extract the bundled archive (`BUNDLED_TAR`): If successful, this path and source "bundled" are available.
3. Check `SERVER_FRONTEND_VERSION` (from `ProgramSetting`): If pinned and not "bundled", check if the version exists in the cache and if its `api_level` is compatible with `API_LEVEL`. If valid, prune older versions and return the pinned path and source "pinned".
4. If the bundled path was successfully extracted, prune older versions and return the bundled path and source "bundled".
5. Check the legacy directory (`LEGACY_DIR`): If it contains `index.html`, return this path and source "legacy".
6. If no source is found, return `None` and source "none", indicating the API runs without a frontend.

### Extracting a Bundled Archive
1. Call `archive_version` on the `tar_path` to read the `version.json` and validate the version string.
2. Check if the target version directory already exists and contains `index.html`; if so, reuse it.
3. If not present, create a temporary directory (`tmp`).
4. Extract the archive contents into `tmp`, ensuring paths are safe using `_safe_members`.
5. Validate that `tmp` contains `index.html`.
6. Atomically replace the target directory (`target`) with the temporary directory (`tmp`) using `os.replace`.
7. Log the successful extraction.

## Changing it
### Changing the Frontend Source Priority
1. Modify the logic within `resolve` to change the order in which checks (e.g., checking `SERVER_FRONTEND_DIR` vs. checking `BUNDLED_TAR`) are executed.
2. If changing the order affects how `prune` is called, ensure the necessary `protect` tuples are updated in `resolve`.

### Adjusting Cache Management
1. Change the `KEEP_VERSIONS` constant to alter the maximum number of versions retained.
2. Modify the `protect` tuple passed to `prune` in `resolve` if specific versions must be exempt from cleanup.

## Contracts & pitfalls
- The `resolve` function relies on `ProgramSetting` values being correctly loaded from [ai/config.md](/ai/config.md).
- The extraction process in `extract` assumes `version.json` exists at the root of the archive and contains a valid `version` field.
- The `api_level` check in `resolve` is a hard gate: if the pinned version's `api_level` exceeds `API_LEVEL` (10), it is rejected in favor of the bundled version.
- The `_safe_members` function strictly forbids paths starting with `/` or containing `..` to prevent directory traversal attacks during extraction.

## Configuration
SERVER_FRONTEND_DIR: Controls the local directory path to serve as the frontend (development mode). Default: None.
SERVER_FRONTEND_VERSION: Specifies a specific version ID to load from the cache. Default: None.
