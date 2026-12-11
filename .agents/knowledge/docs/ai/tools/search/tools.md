# Search Tools (`src/ai/tools/search/tools.py`)

This file provides two primary tools, `smart_search` and `grep_file`, for finding text patterns within project files or a single specified file, respectively.

## Look here to
- How do I search the entire project for a pattern in filenames or content?
- Where can I find lines matching a pattern inside only one specific file?
- How do I adjust the default directories that `smart_search` skips?
- What is the difference between using `smart_search` and `grep_file`?
- How can I ensure the search pattern is treated as a literal string instead of a regex?

## Not here
- The definition of a generic search tool interface: see [ai/tools/base.md](/ai/tools/base.md).
- Project root resolution: handled by `get_project_root` from [ai/tools/base.md](/ai/tools/base.md).
- Sanitizing output paths: handled by `sanitize_output_path` from [ai/tools/base.md](/ai/tools/base.md).

## How it works
### Smart Search Flow
1. `smart_search` receives `kwargs` and resolves the `full_path` using `_resolve_path`.
2. It validates and normalizes the `raw_pattern` and `exclude_dirs`.
3. It compiles the pattern for regex search, falling back to literal matching if regex compilation fails.
4. It iterates through directories using `os.walk(full_path)`, filtering directories using `is_excluded` to skip specified and default excluded paths.
5. It collects all matching filenames based on regex or literal match.
6. It attempts to execute `grep` via `subprocess.run` if available, using `exclude_list` for `--exclude-dir`. If `grep` is unavailable, it calls `_python_grep`.
7. `_python_grep` walks paths, reads files (skipping binary files), and collects context-aware matches.
8. The results are paginated based on the maximum of filename matches and content matches.
9. The final dictionary is returned, including pagination metadata.

### Python Grep Flow (`_python_grep`)
1. `_python_grep` compiles the pattern, falling back to escaped literal matching if regex compilation fails.
2. If `root` is a file, it processes only that file; otherwise, it walks the directory structure.
3. It iterates over paths, skipping excluded paths and binary files (checked by reading the first 8192 bytes).
4. It finds all line indices (`hits`) matching the regex.
5. It determines the set of lines to show (`shown`) including context lines (`context`).
6. It formats the output, inserting `--` separators between groups of matches from different locations.

### Grep File Flow (`grep_file`)
1. `grep_file` validates that the provided `path` exists and is a file, resolving it via `_resolve_path`.
2. It parses `context`, `max_matches`, and `ignore_case` from `kwargs`.
3. It compiles the pattern, falling back to escaped literal matching if regex compilation fails.
4. It reads all lines from the file.
5. It finds all matching line indices (`hits`).
6. It limits results to `max_matches` and iterates through the hits, calculating start/end ranges based on `context`.
7. It formats the output, inserting `--` separators between distinct match groups.

## Changing it
### Modifying `smart_search` Exclusions
1. Update the `default_excludes` list within `smart_search` to include new default directories.
2. If you need to change how user-provided exclusions are processed, modify the logic within `is_excluded` in `smart_search`.
3. Ensure any changes to exclusion logic are tested against the behavior of `_python_grep` if that path is taken.

### Changing `grep_file` Context Window
1. Modify the `context` default value (currently 2) in `grep_file`'s argument parsing.
2. Update the logic in `grep_file` where `start` and `end` are calculated to reflect the new context size.
3. Verify that the output formatting correctly handles the new context size when generating the output string.

## Contracts & pitfalls
- `smart_search` relies on `shutil.which("grep")` to determine if the external `grep` command is available; if not, it falls back to the slower `_python_grep`.
- `_python_grep` assumes UTF-8 encoding but uses `errors="replace"` for robustness; binary file detection is limited to checking for a NUL byte in the first 8KB.
- `smart_search`'s regex conversion (`*` to `.*`) is simplistic and only applies if no other regex characters are present.
- `grep_file` relies on `_resolve_path` to correctly map input paths to the project structure.

## Configuration
No configuration.
