# Filesystem tools (`src/ai/tools/filesystem/tools.py`)

This file provides a suite of tools for interacting with the project's filesystem, including listing directories, reading/writing/patching files, and deleting files or empty directories.

## Look here to
- how to list the contents of a directory while controlling the recursion depth
- what the exact process is for replacing a specific block of text within a file
- how to read a file only for a specific line range (start\_line/end\_line)
- what checks are performed before writing content to prevent overwriting non-empty files
- how to handle JSON-style escapes when reading or writing text content
- what the difference is between `write_file` and `patch_file`

## Not here
- The core definition of a tool interface: defined in [ai/tools/base.md](/ai/tools/base.md).
- Project root resolution logic: handled by `get_project_root` from [ai/tools/base.md](/ai/tools/base.md).
- General AI system initialization: handled in [ai/__init__.md](/ai/__init__.md).

## How it works
### Listing directory structure (`read_dir`)
1. Input paths are processed using `ensure_list` and depth is cast to an integer.
2. For each path, `_resolve_path` determines the absolute target directory.
3. `get_structure` recursively traverses the directory:
    a. If `current_depth > 0`, it calls itself on subdirectories with `current_depth - 1`.
    b. If `current_depth == 0`, subdirectories are marked as `"[Sub-entries hidden. Increase depth to see.]"`.
4. Results are aggregated, and if any path fails, the function returns a `FAILED` status summarizing errors.

### Reading file content (`read_file`)
1. Input paths are converted to a list using `ensure_list`.
2. `start_line` and `end_line` are parsed as integers, determining if ranged reading is active.
3. For each path:
    a. `_resolve_path` finds the full path.
    b. The file is opened and read entirely into `content`.
    c. If ranged, the content is sliced based on `start_line` and `end_line`, and line ranges are recorded.
    d. Results are stored, and if any read fails, a `FAILED` status is returned.

### Patching file content (`patch_file`)
1. The file is read entirely into `content`.
2. Input `search` and `replace` blocks are normalized (CRLF to LF).
3. Escape sequences in `search` are checked/unescaped using `_looks_escaped` and `_unescape_text`.
4. If the normalized `search` is not found, `_match_ignoring_indent` attempts a match, adjusting `replace` based on indentation differences.
5. If a match is found and unique, `new_content` is created by replacing the first occurrence.
6. `_duplicate_warning` checks for immediate duplication after replacement.
7. The file is overwritten with `new_content`, and `_write_result` checks for syntax warnings.

### Writing file content (`write_file`)
1. The input `content` is processed by `_fix_escapes` to handle JSON-style escapes.
2. The destination path is resolved via `_resolve_path`.
3. A check prevents overwriting a non-empty existing file with empty content.
4. The directory structure is ensured using `os.makedirs(..., exist_ok=True)`.
5. The file is written using the unescaped content.
6. `_write_result` checks the resulting file for syntax errors in `.py` or `.json` files.

## Changing it
### Modifying directory traversal depth in `read_dir`
1. Adjust the logic within `get_structure` to change the recursion condition or the value passed to the recursive call.
2. Update the default value for `depth` in the `read_dir` signature if the default behavior needs to change.

### Changing file content replacement logic in `patch_file`
1. Modify the logic within `_match_ignoring_indent` to change how indentation differences (`first_delta`, `body_delta`) are calculated or applied to `replace`.
2. If the goal is to change how uniqueness is enforced, modify the check `content_normalized.count(search_normalized) > 1`.

### Altering file writing behavior in `write_file`
1. Change the check `if not content.strip() and os.path.isfile(full_path) and os.path.getsize(full_path) > 0:` to allow empty writes under different conditions.
2. Modify the call to `_write_result` to change which notes are passed or how the warning is constructed.

## Contracts & pitfalls
- `patch_file` requires the `search` block to appear exactly once; failure to provide sufficient context will result in a `FAILED` status.
- `write_file` explicitly refuses to replace a non-empty file with empty content; use `delete_file` or `patch_file` instead.
- `read_file` when using line ranges (`start_line`/`end_line`) returns a `line_ranges` dictionary alongside the file content.
- `patch_file` relies on `_match_ignoring_indent` for tolerance; if indentation is complex, the match may fail even if the text is logically present.
- `write_file` content must use real line breaks, not `\n` escapes, unless the content is being unescaped via `_fix_escapes`.

## Configuration
No configuration.
