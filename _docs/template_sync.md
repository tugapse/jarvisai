## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **template_sync.py** | [/ai/template_sync.py](/ai/template_sync.py) |

This component is responsible for synchronizing the system's default template directory (`<root>/system`) with the shipped, authoritative templates (`assets/templates/system`). It ensures that the local system configuration reflects the latest versions provided by the application build. The synchronization process involves comparing file hashes to determine if files are missing, unchanged, or if they have been modified locally.

The module acts as a critical service layer component, managing the integrity of core application assets. It reads and writes a manifest file (`.templates.json`) within the destination directory to track the hashes of files as they were last written. This mechanism allows it to differentiate between files that are genuinely new/changed from the shipped source and files that have been manually edited by the user, which are then safely backed up before replacement.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `sync_system_templates` | Function | Brings `dst_root` (system) up to date with `src_root` (shipped templates). Accepts optional `skip` callable to exclude runtime paths. Returns a list of relative paths of files that were backed up due to detected manual edits. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function iterates over all files found in the source directory (`src_root`). For each file, it calculates the SHA256 hash of both the source and the destination. If the hashes differ, it checks the existing manifest. If the destination file exists and its current hash does not match the hash recorded in the manifest, it is considered potentially edited by the user and is moved to a dated backup directory before the source file overwrites it. The manifest is updated with the new hashes after all files are processed.
- **Side Effects:** Reads and writes to the filesystem extensively (reading source/destination files, creating backup directories, writing the manifest).
- **Error Handling:** Catches `OSError` during file updates, logging an error and retaining the old hash in the `new_manifest` if the update fails. It also catches `OSError` when writing the final manifest, logging the failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `logging`, `os`, `shutil`, `time`, `typing`.
- **Internal:** None.