# ai/functions.py (`ai/functions.py`)

This file provides core utility functions for system interaction, file I/O, logging, and environment introspection within the application.

## Look here to
- How to gather concise system information for LLM prompts?
- Where is the logic to recursively find files by extension within a directory?
- How to resolve an input string into either a user-specific file or a direct file path?
- What are the functions for setting and clearing the console title/screen?
- How to ensure a directory structure exists before writing a file?
- How to format elapsed time between two datetime objects?

## Not here
- The definition of `ContextFile` objects: see [ai/core/context_file.md](/ai/core/context_file.md).
- The structure of configuration settings: see [ai/config.md](/ai/config.md).
- The specific color definitions: see [ai/color.md](/ai/color.md).

## How it works
### Getting System Info
1. `get_system_info_prompt_concise()` captures the current time using `datetime.datetime.now().isoformat(timespec='seconds')`.
2. It constructs the OS string using `platform.system()`, `platform.release()`, and `platform.machine()`.
3. It returns a dictionary containing the 'time' and 'os' keys.

### File Searching
1. `get_files(directory, extension)` converts the input `directory` string to a `Path` object.
2. It checks if the base path exists; if not, it logs an error and calls `sys.exit(1)`.
3. It constructs a `search_pattern` based on whether `extension` is provided.
4. It iterates over results from `base_path.rglob(search_pattern)`, appending `ContextFile(filename=str(filepath.resolve()))` for each file found.

### File Reading
1. `read_file(filename)` converts the input `filename` to a `Path` object.
2. It checks for file existence; if missing, it logs an error and calls `sys.exit(1)`.
3. It attempts to read the file content using `file_path.read_text(encoding="utf-8")`, exiting on any exception.

### Path Resolution and Content Retrieval
1. `resolve_path_and_get_content(input_value, base_folder_setting, default_ext)` first checks if `input_value` is empty, returning `""` if true.
2. It retrieves the user directory path using `ProgramConfig.get_current().get(base_folder_setting)`.
3. If the user directory exists, it constructs a path by potentially appending `default_ext` and checks if the resulting `user_path` exists and is a file; if so, it reads and returns the content.
4. If not found in the user directory, it checks if `input_value` itself points to an existing file path; if so, it reads and returns the content.
5. If neither check succeeds, it returns an empty string.

### File Writing
1. `write_to_file(filename, content, filemode, silent)` resolves the `filename` to an absolute path.
2. It calls `ensure_directory_exists(str(file_path.parent), silent=silent)` to guarantee the parent directory exists.
3. It opens the file using the specified `filemode` and encoding, writing the `content`.
4. It flushes the file handle and exits on any write exception unless `silent` is true.

### Logging Flow
1. `log(text, ...)` first formats the text using `get_formatted_text`.
2. It checks for `ACTIVE_LOG_FILENAME` and writes the formatted text to it using `write_to_file` in append mode if set.
3. It checks for `SESSION_LOG_FILENAME` and writes the raw text to it if set.
4. If `LOCK_LOG` is false, it prints the formatted text to `stdout`.
2. `error(text, ...)` performs similar logging to `log`, but also captures the current time, file name, and line number, and *always* prints the formatted text to `stdout`.

### Directory Creation
1. `ensure_directory_exists(path, silent)` checks if the `path` exists using `os.path.exists`.
2. If it does not exist, it calls `os.makedirs(path, exist_ok=True)`.
3. It logs the creation event unless `silent` is true, exiting on `OSError`.

## Changing it
### Modifying File Search Recursion
1. Change the `search_pattern` logic within `get_files` if the globbing behavior needs to change (e.g., adding specific file type exclusions).
2. If the search needs to be non-recursive, replace `base_path.rglob(search_pattern)` with `base_path.glob(search_pattern)`.

### Changing Path Resolution Logic
1. Modify the order of checks inside `resolve_path_and_get_content` to prioritize different resolution strategies (e.g., checking direct path before user directory).
2. Adjust the logic for appending `default_ext` in `resolve_path_and_get_content` if the extension detection needs refinement.

### Customizing Logging Output
1. To change how errors are logged, modify the logic inside `error()` to alter what information is captured (e.g., adding process ID).
2. To change the console output behavior, modify the `LOCK_LOG` or `LOCK_DEBUG` global flags or the conditional checks in `log()` and `debug()`.

## Contracts & pitfalls
- `read_file` and `get_files` will cause a hard exit (`sys.exit(1)`) if the specified file or directory does not exist.
- `write_to_file` will cause a hard exit (`sys.exit(1)`) if writing fails, unless `silent=True` is passed.
- `resolve_path_and_get_content` relies on `ProgramConfig.get_current()` being correctly initialized by the main application entry point.
- The logging functions (`log`, `debug`, `error`) rely on global state variables (`ACTIVE_LOG_FILENAME`, `LOCK_LOG`, etc.) being set correctly before use.
- `get_system_info_prompt_concise` assumes `datetime` and `platform` modules provide standard OS information.

## Configuration
- `LOCK_LOG`: Controls whether messages are printed to stdout when logging is active. Default: `False`.
- `LOCK_DEBUG`: Controls whether debug messages are printed to stdout when logging is active. Default: `True`.
- `ACTIVE_ERROR_FILENAME`: Controls the path where critical errors are appended. Default: `None`.
- `SESSION_ERROR_FILENAME`: Controls the path where session errors are appended. Default: `None`.
- `ACTIVE_LOG_FILENAME`: Controls the path where general logs are appended. Default: `None`.
- `SESSION_LOG_FILENAME`: Controls the path where session logs are appended. Default: `None`.
- `ProgramSetting.ROOT_DIRECTORY`: Controls the root directory used by `get_root_directory()`. Default: `~/Ai`.
