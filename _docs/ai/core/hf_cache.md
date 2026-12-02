## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **hf_cache** | [ai/core/hf_cache.py](/ai/core/hf_cache.py) |

This component is responsible for implementing a local-first resolution strategy for Hugging Face models. Its primary function is to check for model artifacts on the local filesystem—either as a direct path or within the standardized Hugging Face cache structure—before attempting any network download. This ensures that operations can proceed offline if a complete, valid snapshot is available.

This module acts as a critical service layer within the application's resource loading architecture. It interfaces with the underlying model loading mechanism (via the `loader` callable) and determines the appropriate source (`SOURCE_PATH`, `SOURCE_CACHE`, or `SOURCE_REMOTE`) for loading. It relies on [ai/functions.md](/ai/functions.md) for logging and debugging operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelNotCachedError` | Class | Raised when offline mode is forced and the requested model is not available locally. |
| `ResolvedModel` | Class | A frozen dataclass describing where a model should be loaded from, including its source type and whether local-only loading is permitted. |
| `offline_forced()` | Function | Checks environment variables (`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`) to determine if offline mode is active. |
| `hub_cache_dirs()` | Function | Returns a list of candidate directories where the Hugging Face hub cache might reside, checking several environment variables. |
| `repo_folder_names()` | Function | Generates the potential cache folder names (e.g., `models--org--repo`) that a given model ID might correspond to within the cache structure. |
| `find_local_snapshot()` | Function | Iterates through all known cache directories and repository structures to find the absolute path of a complete, usable model snapshot for a given model ID. |
| `resolve_model()` | Function | The core resolution function. It attempts to find the model locally (direct path or cache) and returns a `ResolvedModel`, raising `ModelNotCachedError` if offline mode is active and no local copy exists. |
| `load_pretrained()` | Function | Orchestrates the loading process. It uses `resolve_model` to determine the source and calls the provided `loader` function, including a retry mechanism if a cached snapshot fails to load while the network is available. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system prioritizes direct path existence, then searches the hierarchical cache structure using `hub_cache_dirs` and `repo_folder_names` to locate a complete snapshot. The `is_complete_snapshot` function verifies the presence of `config.json` and necessary weight shards. `load_pretrained` implements a fallback logic: if loading from a cached snapshot fails with an `OSError`, it attempts a single retry against the remote hub if offline mode is not enforced.
- **Side Effects:** Reads environment variables (`os.environ`) to determine offline status and cache locations. Reads and writes to the filesystem (checking for file existence, reading JSON index files, and accessing cache directories).
- **Error Handling:** Explicitly raises `ModelNotCachedError` when offline mode is active and no local copy is found. It catches `OSError` during loading to trigger the remote retry mechanism in `load_pretrained`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `HF_HUB_OFFLINE` — Controls whether Hugging Face hub operations should be restricted to local files only.
- `TRANSFORMERS_OFFLINE` — Controls whether Hugging Face hub operations should be restricted to local files only.
- `HF_HUB_CACHE` — Specifies a custom directory for the Hugging Face hub cache.
- `HUGGINGFACE_HUB_CACHE` — Specifies an alternative custom directory for the Hugging Face hub cache.
- `HF_HOME` — Specifies the base directory for Hugging Face configuration and cache.
- `XDG_CACHE_HOME` — Specifies the XDG-compliant cache directory location.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `pathlib`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md)
