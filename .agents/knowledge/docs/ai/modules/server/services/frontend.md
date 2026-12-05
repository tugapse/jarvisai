# Frontend Service (`ai/modules/server/services/frontend.py`)

This file determines which version of the web frontend to serve—prioritizing local directory settings, cached versions, or bundled archives—and manages the caching lifecycle.

## Look here to
- How to force the server to use a specific local directory for the frontend?
- What is the priority order when selecting the frontend source (directory, cache, bundled, legacy)?
- How do I ensure old frontend versions are cleaned up using `prune`?
- Where is the logic to safely extract a frontend archive (`frontend.tar.gz`)?
- How can I check if a pinned version is valid before serving it?

## Not here
- The definition of `ProgramSetting` keys: see [ai/config.md](/ai/config.md).
- The implementation of system directory resolution: see [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- Logging output details: see [ai/functions.md](/ai/functions.md).

## How it works
### Resolving Frontend Source
1. Check `SERVER_FRONTEND_DIR` setting: If set and contains `index.html`, return that path and source "dir".
2. Attempt to extract the bundled archive (`BUNDLED_TAR`): If successful, extract it to the cache root, and proceed to check pinned versions.
3. Check `SERVER_FRONTEND_VERSION` setting: If set and not "bundled", check the cache for that version. If valid and API level permits, prune old versions and return the path and source "pinned".
4. If bundled extraction succeeded, prune any existing versions matching the bundled version, and return the bundled path and source "bundled".
5. Check legacy directory (`LEGACY_DIR`): If it contains `index.html`, return that path and source "legacy".
6. Fallback: If no source is found, return `None` and source "none".

### Extracting a Version
1. Call `archive_version` on the input tar path to read `version.json`.
2. Check if the target version is valid (no slashes, not reserved).
3. Check if the target folder already exists and has `index.html`; if so, reuse it.
4. Create a temporary directory (`tmp`).
5. Extract the archive contents into `tmp`, ensuring members are safe using `_safe_members`.
6. If extraction is successful and `index.html` exists in `tmp`, atomically replace the old target directory with `tmp` using `os.replace`.
7. Return the target path and version info.

## Changing it
### Changing Frontend Source Priority
1. Modify the logic within `resolve` to change the order of checks (e.g., move the check for `SERVER_FRONTEND_DIR` after the bundled extraction).
2. If changing the order affects caching, update the logic in `prune` to ensure the new priority is respected during cleanup.

### Modifying Archive Extraction Safety
1. Adjust the validation logic inside `_safe_members` if new types of path traversal or file structures need to be permitted or disallowed.
2. If changing the extraction mechanism, ensure the fallback logic in `extract` correctly handles the `try...except` block to prevent data loss.

## Contracts & pitfalls
- The `resolve` function relies on `ProgramSetting.SERVER_FRONTEND_DIR` being a valid path that can be expanded via `os.path.expanduser`.
- The bundled extraction relies on `frontend.tar.gz` being present at `PACKAGE_DIR / "frontend.tar.gz"`.
- Pinned versions must have a valid `version.json` containing a dictionary with a "version" key, or they will be treated as invalid.
- The `prune` function relies on `cached_versions` correctly identifying directories that contain `index.html` to be considered valid cache entries.
- The `extract` function uses `os.replace` for atomic replacement; failure during this step will leave the temporary directory for cleanup.

## Configuration
SERVER_FRONTEND_DIR: Controls the path to a local directory build to serve as frontend. Default: None.
SERVER_FRONTEND_VERSION: Specifies a pinned version ID to serve from the cache. Default: None.
