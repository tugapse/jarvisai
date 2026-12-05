# Template Synchronization (`src/ai/template_sync.py`)

This file synchronizes the system's default template files located in `assets/templates/system` into the runtime configuration directory `system/`, managing versioning via a manifest.

## Look here to
- How to force a complete re-sync of all system templates from the shipped assets?
- Where is the logic to detect if a template file has been manually edited by the user?
- How to prevent certain directories from being included in the template synchronization process?
- What is the exact process for backing up a file when it is overwritten by a newer shipped version?

## Not here
- User-specific template overrides: Handled by the `user/` directory, which is checked before this sync runs.
- Template content definitions: The actual template content is located in `assets/templates/system`.
- Manifest loading/saving: The core logic is in `_load_manifest`, but the overall synchronization flow is in `sync_system_templates`.

## How it works
### Syncing System Templates
1. The function `sync_system_templates` is called, taking the shipped source root (`src_root`) and the destination system root (`dst_root`).
2. It loads the existing template manifest from `dst_root/.templates.json` using `_load_manifest`.
3. It iterates over all files in the shipped source using `_template_files`, respecting any provided `skip` callable.
4. For each relative path (`rel`), it calculates the SHA256 hash of the source file (`shipped`).
5. It checks the destination file: if it exists, its current hash (`current`) is calculated.
6. If `current` is not equal to `shipped`:
    a. If `current` exists and the hash in the loaded `manifest` does not match `current`, the destination file is considered hand-edited; it is copied to a dated backup folder in `dst_root/backup/<date>/` using `shutil.copy2`, and the path is recorded in `backed_up`.
    b. The source file is copied over the destination file using `shutil.copy2`.
    c. The `changed` flag is set to true.
7. A new manifest entry is created for `rel` with the `shipped` hash.
8. After iterating, if `changed` is true or the `new_manifest` differs from the old `manifest`, the `new_manifest` is written back to `dst_root/.templates.json`.
9. If any files were backed up, a warning is logged detailing the backup location.

## Changing it
### Modifying the backup retention policy
1. Change the `BACKUP_DIR` constant to alter the base directory name for backups.
2. Modify the date formatting string within `sync_system_templates` if a different timestamp format is required for the backup folder.
3. Ensure that any calling code is aware of the new backup directory structure.

### Changing the file traversal exclusion logic
1. Modify the `skip` callable passed into `sync_system_templates` to implement new path filtering rules.
2. Update the logic within `_template_files` if the traversal needs to change how it handles directory pruning (`dirs[:] = sorted(...)`).

## Contracts & pitfalls
- The manifest (`.templates.json`) must contain only string values for file hashes, as enforced by `_load_manifest`.
- If an `OSError` occurs during file update, the system attempts to retain the old hash from the manifest in `new_manifest` if it existed, preventing accidental removal of tracking data.
- The system relies on `shutil.copy2` preserving metadata during synchronization.
- The backup mechanism creates a new, uniquely dated folder for every run, meaning old backups are not automatically pruned.

## Configuration
No configuration.
