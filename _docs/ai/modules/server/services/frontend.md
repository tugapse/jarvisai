## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| FrontendService | /ai/modules/server/services/frontend.py |

This component is responsible for determining which version of the web frontend should be served by the server. It implements a prioritized fallback mechanism, checking configuration settings, cached versions, and bundled assets in a specific order to ensure the correct UI is available. Its primary responsibility is to resolve the active frontend path and metadata.

This service acts as a critical routing and resolution layer within the application's service architecture. It interacts with configuration via [ai/config.md] and manages filesystem operations using [ai/services/directory_manager.md] to locate and extract frontend builds. It coordinates with [ai/functions.md] for logging and output.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `FrontendError` | Class | Custom exception raised when a frontend archive or folder is unusable. |
| `cache_root()` | Function | Returns the absolute path to the system directory designated for frontend caching. |
| `read_version(folder: Path)` | Function | Reads and parses the `version.json` file from a given directory, returning its contents. |
| `archive_version(tar_path: Path)` | Function | Opens a gzipped tarball and extracts the `version.json` metadata from its root. |
| `extract(tar_path: Path, root: Optional[Path] = None)` | Function | Extracts a frontend archive into a versioned directory within the cache, handling atomicity and reuse. Returns the target path and version info. |
| `cached_versions(root: Optional[Path] = None)` | Function | Scans the cache root and returns a list of available frontend versions, sorted by modification time (newest first). |
| `prune(keep: int = KEEP_VERSIONS, protect: tuple = (), root: Optional[Path] = None)` | Function | Deletes older, unprotected frontend versions from the cache based on the `keep` count. |
| `resolve(config=None, bundled: Path = BUNDLED_TAR, legacy: Path = LEGACY_DIR, root: Optional[Path] = None)` | Function | The main entry point. Determines and returns the path to the frontend to serve, along with its metadata (version and source). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `resolve` function implements a strict five-step resolution hierarchy: 1. `SERVER_FRONTEND_DIR` (config), 2. Bundled Tarball extraction, 3. Pinned Version (config), 4. Bundled Version, 5. Legacy Folder. Helper functions manage file system traversal, archive extraction, and version metadata parsing.
- **Side Effects:** Reads and writes to the filesystem (creating directories, extracting archives, deleting old versions via `shutil.rmtree`). It also interacts with the network/system state implicitly via `DirectoryManager().get_system_dir()`.
- **Error Handling:** Catches `OSError` and `ValueError` during JSON reading in `read_version`. `FrontendError` is raised for invalid archive structures or paths. Extraction failures are caught and logged via `func.error` in `resolve`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `SERVER_FRONTEND_DIR` — Specifies a local directory containing a build to serve directly (development mode).
- `SERVER_FRONTEND_VERSION` — Specifies a specific version hash/name to load from the cache.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `shutil`, `tarfile`, `tempfile`, `pathlib`, `typing`.
- **Internal:** [ai/functions.md], [ai/config.md], [ai/services/directory_manager.md].
