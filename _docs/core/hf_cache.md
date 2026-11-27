## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **hf_cache** | [core/hf_cache.py](/core/hf_cache.py) |

This component provides a local-first resolution mechanism for Hugging Face models. Its primary responsibility is to check for model artifacts on the local filesystem—either as a direct path or within the structured HF hub cache—before attempting any network communication. This ensures fast, offline loading when possible.

This module serves as a critical service layer within the application's resource loading pipeline. It sits between the high-level model loading functions and the underlying model implementation, abstracting away the complexity of cache location discovery, snapshot validation, and offline mode enforcement, which is crucial for robust deployment environments.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelNotCachedError` | Class | Raised when offline mode is forced and the requested model is not found locally. |
| `ResolvedModel` | Class | A dataclass holding metadata about a model's resolved location, including whether it is local or remote. |
| `offline_forced` | Function | Checks system environment variables to determine if offline mode is active. |
| `hub_cache_dirs` | Function | Gathers a prioritized list of potential directories where the Hugging Face hub cache might reside. |
| `repo_folder_names` | Function | Generates the list of possible directory names used to store a specific model ID within the cache structure. |
| `find_local_snapshot` | Function | Searches all configured cache directories to find the most appropriate, complete local snapshot for a given model ID. |
| `resolve_model` | Function | Determines the definitive source (local path, cache path, or remote ID) for a model, respecting offline constraints. |
| `load_pretrained` | Function | Orchestrates the loading process, first attempting local resolution, and falling back to a network retry only if the initial local load fails and the network is permitted. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system prioritizes loading from a direct path, then searches through multiple candidate cache directories (`hub_cache_dirs`) using known repository folder patterns (`repo_folder_names`). Snapshot validation (`is_complete_snapshot`) ensures the found directory contains necessary files (`config.json` and complete weights). The `load_pretrained` function implements a retry logic: if a local cache load fails with an `OSError`, it attempts a network load only if the resolution was from the cache and offline mode is not active.
- **Side Effects:** Reads from the filesystem extensively (checking for paths, listing directories, reading JSON files). Interacts with the network only when `load_pretrained` falls back to a remote load. Reads system environment variables.
- **Error Handling:** Raises `ModelNotCachedError` if offline mode is active and no local copy is found. Catches `OSError` during loading attempts to trigger the network retry mechanism in `load_pretrained`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `HF_HUB_OFFLINE` — Controls whether Hugging Face hub operations are forced offline.
- `TRANSFORMERS_OFFLINE` — Controls whether Hugging Face hub operations are forced offline.
- `HF_HUB_CACHE` — Specifies a custom directory for the HF hub cache.
- `HUGGINGFACE_HUB_CACHE` — Specifies an alternative custom directory for the HF hub cache.
- `HF_HOME` — Specifies the base directory for Hugging Face configuration and cache.
- `XDG_CACHE_HOME` — Specifies the XDG-compliant cache directory location.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `dataclasses`, `pathlib`, `typing`.
- **Internal:** [ai.functions](/ai/functions.py)