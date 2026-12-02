## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| template_sync | /src/ai/template_sync.py |

This component is responsible for synchronizing the system's default template files, located in the shipped directory (`assets/templates/system`), with the runtime system directory (`<root>/system`). Its primary responsibility is to ensure that the local system templates reflect the latest versions shipped with the application, while intelligently handling user modifications.

It acts as a synchronization service within the application architecture. It compares the hashes of files in the shipped source against those in the destination system directory. If a file is different and has been modified by the user (as indicated by a mismatch with the stored manifest hash), it backs up the user's version before overwriting it with the shipped version.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `sync_system_templates` | Function | Brings the destination directory up to date with the source directory. It accepts the source root, destination root, and an optional skip function. Returns a list of relative paths of files that were backed up due to detected user edits. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The function iterates over all files in the source directory using `_template_files`. For each file, it calculates the SHA256 hash of both the source and destination files. If the hashes differ, it checks the existing manifest. If the current destination hash does not match the recorded manifest hash, the file is considered user-edited, copied to a dated backup directory, and then the source file overwrites the destination file. Finally, the manifest is updated with the new hashes.
- **Side Effects:** Reads from and writes to the filesystem (reading source/destination files, creating backup directories, writing the `.templates.json` manifest). It also logs errors and warnings.
- **Error Handling:** Catches `OSError` during file updates, logging the error and retaining the old manifest hash for that file if the update fails. It also catches `OSError` when writing the final manifest, logging the failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `logging`, `os`, `shutil`, `time`, `typing`
- **Internal:** None
