## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Frontend Service | /modules/server/services/frontend.py |

This component is responsible for determining which version of the frontend web interface the server should serve. It implements a strict fallback mechanism, prioritizing configuration settings over cached or bundled assets to ensure a predictable serving path. The logic checks for a directory specified in configuration, then attempts to use a version pinned in the cache, followed by extracting a bundled archive, and finally falling back to a legacy directory.

This service acts as a critical routing layer within the application's service architecture. It interfaces with the filesystem to locate and manage frontend assets, leveraging the [DirectoryManager](/ai/services/directory_manager.md) to establish system directories. It relies on configuration settings from [ProgramSetting](/ai/config.md) to guide its search order and manages version control through caching mechanisms.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `FrontendError` | Class | Custom exception raised when a frontend archive or folder cannot be used. |
| `cache_root` | Function | Returns the absolute path to the system-wide frontend cache directory. |
| `read_version` | Function | Reads and parses the `version.json` file from a given frontend folder, returning its contents or an empty dictionary on failure. |
| `_safe_members` | Function | Validates members of a tar archive, ensuring no path traversal or unsafe file types are present. |
| `archive_version` | Function | Extracts the version metadata from the root of a given frontend archive. |
| `extract` | Function | Extracts a tar archive into the cache, handling atomic replacement and reusing existing extractions. Returns the path to the extracted folder and its version info. |
| `cached_versions` | Function | Scans the cache root and returns a list of available frontend versions, sorted by modification time (newest first). |
| `prune` | Function | Deletes older frontend versions from the cache based on a specified retention count, protecting specified versions. |
| `_setting` | Function | Safely retrieves a configuration value for a given `ProgramSetting`, returning it as a stripped string or `None`. |
| `resolve` | Function | The primary entry point. Determines and returns the path to the frontend folder to serve, along with its version and source metadata. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `resolve` function orchestrates a prioritized search: 1. Configured directory check. 2. Bundled archive extraction/check. 3. Pinned version check (with API level validation). 4. Legacy directory check. 5. Default to API-only mode. The `extract` function uses temporary directories and atomic renaming (`os.replace`) to ensure that the cache state is never corrupted during extraction.
- **Side Effects:** Extensive filesystem interaction is performed, including reading/writing JSON files (`read_version`), creating/deleting directories (`cache_root`, `extract`, `prune`), and manipulating tar archives (`extract`, `archive_version`).
- **Error Handling:** `FrontendError` is raised for invalid archive structures or unsafe paths. `resolve` handles failures during bundled extraction by logging an error and proceeding to the next fallback. `prune` uses `ignore_errors=True` when removing old versions.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_FRONTEND_DIR` — Specifies a local directory path to serve the frontend from directly (development mode).
- `SERVER_FRONTEND_VERSION` — Specifies a specific version hash or name to pin and serve from the cache.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `shutil`, `tarfile`, `tempfile`, `pathlib`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.config.ProgramSetting](/ai/config.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md).