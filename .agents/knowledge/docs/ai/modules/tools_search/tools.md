# Tools Search (`src/ai/modules/tools_search/tools.py`)

This file provides two primary tools, `smart_search` and `grep_file`, for finding text patterns within project files or a single specified file.

## Look here to
- How do I search the entire project directory for a pattern in file names or content?
- Where can I find lines matching a pattern inside only one specific file?
- How do I control which directories are skipped during a broad project search?
- What is the difference between `smart_search` and `grep_file`?
- How can I ensure the search pattern is treated as a literal string instead of a regex?

## Not here
- The definition of the `@tool` decorator: found in [ai/tools/base.md](/ai/tools/base.md).
- Project root resolution: handled by `get_project_root` in [ai/tools/base.md](/ai/tools/base.md).
- Path sanitization for output: handled by `sanitize_output_path` in [ai/tools/base.md](/ai/tools/base.md).

## How it works
### Smart Search Flow
1. `smart_search` receives arguments like `pattern`, `path`, `exclude_dirs`, and `page`.
2. It resolves the `full_path` using `_resolve_path`.
3. It compiles the `raw_pattern` into a regex if possible, and determines a `literal_pattern`.
4. It iterates through directories using `os.walk(full_path)`, applying `is_excluded` to prune directories (`dirs[:] = [...]`).
5. For every file/directory encountered, it checks if the name matches the regex or literal pattern, appending matches to `all_matched_filenames`.
6. If the system has `grep`, it executes `subprocess.run(["grep", ...])` across the project, respecting exclusions, to populate `all_raw_lines`. Otherwise, it calls `_python_grep`.
7. It calculates `total_pages` based on the maximum of filename and content matches.
8. It slices the results based on the requested `page` to produce `paginated_filenames` and `paginated_content`.
9. If the current page is not the last, it appends a pagination prompt to `paginated_content`.
10. It returns a success dictionary containing pagination metadata and the paginated results.

### Python Grep Flow (`_python_grep`)
1. `_python_grep` compiles the input `pattern` into a regex.
2. If `root` is a file, it uses that path; otherwise, it walks the `root` directory, collecting all files.
3. It iterates over collected paths, skipping excluded paths.
4. It checks for binary files (presence of NUL byte) before attempting to read.
5. It reads lines and finds all `hits` matching the regex.
6. For each hit, it determines the range of lines to show (context) and appends the formatted string (`path:N:text` or `path-N-text`) to `out`, inserting `--` separators between groups.

### Grep File Flow
1. `grep_file` validates that the provided `path` exists and is a file.
2. It parses `context`, `max_matches`, and `ignore_case` from kwargs.
3. It compiles the pattern into a regex.
4. It reads all lines from the file.
5. It finds all `hits` (indices) matching the regex.
6. It limits hits to `max_matches`.
7. It iterates through the selected hits, calculating the context window (`start`, `end`) for each match.
8. It formats the output, inserting `--` between distinct match groups, and appends a summary if matches were truncated by `max_matches`.

## Changing it
### Adjusting `smart_search` exclusion logic
1. Modify the `is_excluded` function within `smart_search` to change how path normalization or exclusion matching occurs.
2. Ensure that any changes to `exclude_list` logic are documented, as this affects both filename and content searches.
3. Verify that the default excludes (`.git`, `node_modules`, etc.) are correctly maintained or updated.

### Changing `grep_file` context window
1. Modify the `context` default or the logic within `grep_file` to alter how many surrounding lines are shown for a match.
2. Update the `as_int` helper function if new validation constraints are needed for `context`.

## Contracts & pitfalls
- `smart_search` relies on `shutil.which("grep")` to determine if external `grep` is available; if not, it falls back to the slower `_python_grep`.
- `_python_grep` assumes UTF-8 encoding but uses `errors="replace"` for robustness against encoding issues.
- `smart_search`'s filename matching uses regex OR a literal string check against the name; ensure the pattern is correctly escaped if only literal matching is desired.
- `grep_file` requires the input `path` to be a valid, existing file; otherwise, it returns a FAILED status.
- `smart_search` pagination relies on `math.ceil` of the maximum of filename and content matches; changes here will affect the calculated `total_pages`.

## Configuration
No configuration.
