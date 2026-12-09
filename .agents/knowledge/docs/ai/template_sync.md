# Template Synchronization (`src/ai/template_sync.py`)

This file ensures that the local system templates (`<root>/system`) are synchronized with the officially shipped templates (`assets/templates/system`), managing backups for user-modified files.

## Look here to
- How to force a full re-sync of all system templates from the shipped source.
- Where to find the logic that backs up a template file when it has been modified locally.
- How to prevent certain directories from being included in the template synchronization process.
- What the expected structure of the `.templates.json` manifest file is.

## Not here
- Logic for loading user customizations, which are handled separately in `user/`.
- The definition of the shipped templates directory structure itself; this file only reads from it.

## How it works
### Syncing System Templates
1. The function `sync_system_templates` is called, taking the shipped source root (`src_root`) and the destination system root (`dst_root`).
2. It loads the existing template manifest from `dst_root/.templates.json` using `_load_manifest`.
3. It iterates over all files in the shipped source using `_template_files`.
4. For each relative path (`rel`), it calculates the SHA256 hash of the source file (`shipped`).
5. It calculates the hash of the destination file (`current`) if it exists.
6. If `current` equals `shipped`, the file is skipped.
7. If `current` exists but its hash does not match the hash stored in the manifest (`manifest.get(rel) != current`), the destination file is backed up into a dated directory within `dst_root/backup/`.
8. The source file is then copied over the destination file using `shutil.copy2`.
9. The new hash is recorded in `new_manifest`.
10. If any changes occurred or the manifest differs from the original, `new_manifest` is written back to `dst_root/.templates.json`.

## Changing it
### Modifying the Backup Strategy
1. Adjust the logic within the `try...except` block inside `sync_system_templates` to change when a backup is triggered (e.g., only backup if the file is older than X days).
2. Ensure the `backup_root` creation logic correctly handles the date formatting if the backup naming convention needs to change.
3. If changing the backup trigger, update the warning message logged at the end of `sync_system_templates` to reflect the new behavior.

### Excluding Specific Template Paths
1. Modify the `skip` callable passed to `sync_system_templates`.
2. Implement the logic within the provided `skip` function to return `True` for paths that should be ignored during the walk performed by `_template_files`.

## Contracts & pitfalls
- The manifest (`.templates.json`) must contain only string values for file hashes; `_load_manifest` filters out non-string values.
- If an `OSError` occurs during file update, the function attempts to retain the old hash from the manifest in `new_manifest` if it existed, preventing data loss in the manifest itself.
- The system relies on `shutil.copy2` to preserve metadata during synchronization.
- The backup directory structure is created dynamically based on the current timestamp (`time.strftime("%Y%m%d-%H%M%S")`).

## Configuration
No configuration.
