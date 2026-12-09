# KnowledgeBuilder (`src/ai/modules/knowledge/builder.py`)

This file manages the entire process of generating project knowledge—including documentation, component JSON, and symbol references—by orchestrating file scanning, LLM calls, and state management.

## Look here to
- How to configure which file extensions are processed during knowledge generation.
- Where to find the logic for determining if a source file is outdated or missing from the generated output.
- How to implement a custom LLM call wrapper or modify the default LLM interaction.
- How to trigger a full knowledge regeneration based on file changes or a specific mode.
- Where to find the logic for pruning outputs when source files are deleted.
- How to define the system prompt or task templates used for LLM generation.

## Not here
- The specific definition or implementation of the LLM itself (handled by `ai.core.llms.base_llm.py`).
- The structure of the generated knowledge components (defined in `ai/modules/knowledge/schema.py`).
- The mechanism for persisting the build state (managed via `.state.json` in the kind directories).
- The CLI interface for invoking the build process (handled by `KnowledgeService`).

## How it works
### Scanning source files
1. `KnowledgeBuilder.scan()` iterates through the `source_root` using `os.walk()`, respecting `SKIP_DIRS`, `IGNORED_FILES`, and `IGNORED_SUFFIXES`.
2. It filters files based on `self.config.extensions` (or all files if empty) and checks size/content limits via `_wanted()`.
3. It checks for git-ignored paths using `_git_ignored()` if `self.config.all_files` is true.
4. It calls `_mark_name_clashes()` to populate `self.config.full_name_targets` if multiple files share a stem.
5. The resulting list of relative paths is sorted and returned.

### Determining file status
1. `KnowledgeBuilder.file_status(kind, rel)` checks the state file (`.state.json`) for the file's last known SHA.
2. It compares the stored SHA against the current SHA of the source file at `os.path.join(self.config.source_root, rel)`.
3. It returns "ok", "missing", "outdated", or "error" based on file existence and SHA match.

### Planning the build run
1. `KnowledgeBuilder.plan(mode, files, diff_target)` determines the set of files to process.
2. If `files` are provided, it uses `to_rel()` to resolve paths.
3. If `mode` is "diff[:branch]", it calls `git_changed()` to get changed files relative to the target branch.
4. If `mode` is "all" or "changed", it filters all scanned files based on the required status ("missing", "outdated", etc.) for the configured kinds.

### Generating a single output file
1. `KnowledgeBuilder.run()` first calls `prune()` to remove stale outputs.
2. It iterates through the planned files (`queue`) up to `max_files`.
3. For each file, `_kinds_for()` determines which kinds (`docs`, `knowledge`, `symbols`) need building based on the mode.
4. `build_file()` is called for each required kind.
5. `build_file()` calls `build_messages()` to construct the LLM prompt, which includes the source content and a manifest of related files.
6. The LLM call is executed via `self.llm_call()`, and the output is cleaned and validated using `clean_output()` and `validate_output()`.
7. If successful, the output is written to the target path, and the state is updated via `_save_state()`.

### Exporting outputs
1. `KnowledgeBuilder.prune()` identifies outputs whose source files are gone using `orphans()`.
2. It removes these files and updates the state.
3. `KnowledgeService.export()` calls `export_outputs(cfg)` to copy generated files from the kind directories to the configured `export_dir`.

## Changing it
### Changing file inclusion criteria
1. Modify `IGNORED_FILES` or `IGNORED_SUFFIXES` constants to exclude specific file types or names.
2. Adjust `MAX_FILE_BYTES` to change the size limit for files processed in `_wanted()`.
3. Modify `self.config.extensions` in `BuildConfig` or the calling context to restrict processing to specific extensions.

### Modifying the LLM prompt context
1. Update `_system_prompt()` to change the default system instructions by modifying the template files referenced in `ai.services.directory_manager`.
2. Update `_template(TASKS[kind][0])` to change the task description for a specific kind by modifying the corresponding template file.
3. Adjust `CHARS_PER_TOKEN` if the token estimation logic needs refinement.

### Altering output path resolution
1. Modify `BuildConfig.target_rel()` to change how file names are mapped to output names, especially concerning `full_name_targets`.
2. Adjust `BuildConfig.kind_dir()` if the base output structure needs to change.

## Contracts & pitfalls
- The state file (`.state.json`) must be correctly written and read for `file_status` to function; failure to save state means subsequent runs might incorrectly report files as "missing" or "ok".
- `KnowledgeBuilder.scan()` relies on `os.walk()` and standard file system traversal; it will not detect files created outside the `source_root`.
- `_git_ignored()` relies on the presence of a valid `.git` directory in `source_root`; if Git is unavailable, it returns an empty set, potentially including ignored files.
- `build_file()` assumes that if `validate_output()` passes, the output is correct; schema validation errors are caught and retried, but complex logical errors in the LLM output are not guaranteed to be fixed by the retry mechanism.
- `KnowledgeService.build()` uses a non-blocking lock (`self._lock.acquire(blocking=False)`), meaning concurrent calls will raise a `RuntimeError` if a build is already active.

## Configuration
No configuration.
