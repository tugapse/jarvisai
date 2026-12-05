# Filesystem tools (`src/ai/modules/tools_filesystem/tools.py`)

This file provides a suite of tools for interacting with the filesystem, including listing directories, reading/writing/patching files, and deleting files.

## Look here to
- how to list the contents of a directory at a specific depth
- what the exact content of a file is, including line range support
- how to replace a specific block of text within an existing file while preserving surrounding content
- how to create a new file or completely overwrite an existing file
- how to delete a file or an empty directory
- what the specific warnings are when writing or patching `.py` or `.json` files

## Not here
- The definition of the base `tool` decorator: found in [ai/tools/base.md](/ai/tools/base.md).
- The logic for resolving paths relative to the project root: found in [ai/tools/base.md](/ai/tools/base.md) via `_resolve_path`.
- The mechanism for ensuring input arguments are lists: found in [ai/tools/base.md](/ai/tools/base.md) via `ensure_list`.

## How it works
### Listing directory structure
1. Call `read_dir` with a path (defaulting to `@ROOT`) and an optional `depth`.
2. `get_structure` recursively traverses the directory structure based on the `depth` parameter.
3. If `depth` is 0, sub-entries are marked as hidden.
4. The results are returned in a dictionary keyed by the sanitized path.

### Reading file content
1. Call `read_file` providing one or more paths.
2. If `start_line` or `end_line` are provided, the content is truncated to the specified range, and `line_ranges` are recorded.
3. If multiple files are needed, `read_files` calls `read_file` internally.

### Writing/Replacing file content
1. To create/overwrite, call `write_file` providing the full `content`.
2. The content is processed by `_fix_escapes` to handle JSON-style escapes.
3. If the content is empty and the file exists and is non-empty, `write_file` fails to prevent accidental data loss.
4. To modify a section, call `patch_file` with `search` and `replace` blocks.
5. `patch_file` first attempts to match the `search` block; if it fails, it attempts a match ignoring indentation using `_match_ignoring_indent`.
6. The resulting content is written, and a unified diff is generated and returned.

### Deleting a file or empty folder
1. Call `delete_file` with a path.
2. The path is resolved, and a check prevents deletion of the project root.
3. If the path is a directory, `os.listdir` checks if it is empty; if not, deletion fails.
4. If it is a file, `os.remove` is called.

## Changing it
### Modifying how `read_dir` handles depth
1. Locate `read_dir` in `src/ai/modules/tools_filesystem/tools.py`.
2. Adjust the logic within `get_structure` to change how `current_depth` is decremented or how the placeholder `"[Sub-entries hidden. Increase depth to see.]"` is generated.
3. Test against the expected output structure in the tool's documentation.

### Changing the escape sequence handling in file content
1. Modify the `_ESCAPES` dictionary in `src/ai/modules/tools_filesystem/tools.py` to change which characters are unescaped.
2. Update `_unescape_text` if the regex needs adjustment based on the new escape characters.
3. Ensure `ESCAPE_NOTE` reflects the new behavior in `write_file`.

### Altering the indentation matching logic in `patch_file`
1. Modify `_match_ignoring_indent` in `src/ai/modules/tools_filesystem/tools.py` to change how indentation differences (`first_delta`, `body_delta`) are calculated or applied to the `replace` text.
2. Review the logic in `patch_file` that adjusts `replace_normalized` based on the detected `indent` to ensure correct alignment.

## Contracts & pitfalls
- When using `write_file`, content must use real line breaks, not `\n` escapes, unless the content is being unescaped via `_fix_escapes`.
- `patch_file` requires the `search` block to appear exactly once; if it appears multiple times, the operation fails.
- `patch_file` relies on `_match_ignoring_indent` if the exact search fails, which may introduce `INDENT_NOTE` if indentation was ignored during matching.
- `write_file` explicitly refuses to replace a non-empty file with empty content.
- `delete_file` will fail if a directory is not empty.

## Configuration
No configuration.
