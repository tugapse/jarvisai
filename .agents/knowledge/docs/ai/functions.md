# ai/functions.py (`ai/functions.py`)

This file provides core utility functions for system interaction, file I/O, logging, and configuration resolution within the application.

## Look here to
- How to gather concise system information for LLM prompts?
- Where to find the function that resolves an input string to a file path or content?
- How to ensure a directory structure exists before writing a file?
- What is the flow for logging messages to both console and persistent files?
- How to set the console title across different operating systems?

## Not here
- The definition of `ProgramConfig` or `ProgramSetting`: found in [ai/config.md](/ai/config.md).
- The structure of a `ContextFile` object: found in [ai/core/context_file.md](/ai/core/context_file.md).
- The specific color codes used: defined in [ai/color.md](/ai/color.md).

## How it works
### System Info Gathering
1. `get_system_info_prompt_concise()` gathers the current time (`datetime.datetime.now().isoformat(timespec='seconds')`) and OS details (`platform.system()`, `platform.release()`, `platform.machine()`).
2. It returns these values in a dictionary containing 'time' and 'os'.

### File Searching
1. `get_files(directory, extension)` takes a `directory` and optional `extension`.
2. It checks if the `base_path` exists; if not, it logs an ERROR and calls `sys.exit(1)`.
3. It constructs a `search_pattern` based on the extension.
4. It iterates over results from `base_path.rglob(search_pattern)` and appends `ContextFile` objects for existing files to `file_list`.

### File Reading
1. `read_file(filename)` converts the input `filename` to a `Path`.
2. It checks if the file exists; if not, it logs an ERROR and calls `sys.exit(1)`.
3. It attempts to read the file content using `file_path.read_text(encoding="utf-8")`; on any `Exception`, it logs an ERROR and calls `sys.exit(1)`.

### Path Resolution and Content Retrieval
1. `resolve_path_and_get_content(input_value, base_folder_setting, default_ext)` checks if `input_value` is empty; if so, it returns `""`.
2. It retrieves the user directory using `ProgramConfig.get_current().get(base_folder_setting)`.
3. If the user directory exists, it constructs a path by appending the default extension if needed, and checks if the resulting `user_path` exists and is a file; if so, it reads and returns the content.
4. If not found in the user directory, it checks if `input_value` itself is a direct, existing file path; if so, it reads and returns the content.
5. If neither check succeeds, it returns `""`.

### File Writing
1. `write_to_file(filename, content, filemode, silent)` resolves the `filename` to an absolute path.
2. It calls `ensure_directory_exists(str(file_path.parent), silent)` to guarantee parent directories exist.
3. It opens the file using the specified `filemode` and encoding, writes the `content`, and calls `f.flush()`.
4. On any `Exception`, it logs an ERROR (unless `silent` is True) and calls `sys.exit(1)`.

### Logging Flow
1. `log(text, ...)` formats the text using `get_formatted_text`.
2. If `ACTIVE_LOG_FILENAME` is set, it calls `write_to_file` to append to the active log.
3. If `SESSION_LOG_FILENAME` is set, it calls `write_to_file` to append to the session log.
4. If `LOCK_LOG` is False, it prints the formatted text to `stdout`.
5. `error(text, ...)` performs the same logging steps but also captures file/line number information and *always* prints the formatted text to `stdout`.

### Directory Creation
1. `ensure_directory_exists(path, silent)` checks if the `path` exists.
2. If it does not exist, it calls `os.makedirs(path, exist_ok=True)`.
3. It logs an INFO message upon successful creation unless `silent` is True.
4. On `OSError`, it logs an ERROR and calls `sys.exit(1)`.

## Changing it
### Modifying Log Output Behavior
1. Change the global `LOCK_LOG` or `LOCK_DEBUG` variables at the top of the file.
2. If changing logging destinations, modify the logic within `log()` or `debug()` to check for different global filename variables (`ACTIVE_LOG_FILENAME`, etc.).
3. If changing how errors are logged, modify `error()` to alter the data captured (e.g., adding a timestamp format change).

### Changing Default Root Directory Fallback
1. Modify the fallback path construction within `get_root_directory()` if the default `~/Ai` is insufficient.
2. If the fallback logic needs to change, ensure that `ProgramConfig.get_current()` is correctly initialized before calling this function, as it relies on configuration being loaded.

## Contracts & pitfalls
- `read_file` and `get_files` will cause `sys.exit(1)` if the requested file or directory does not exist, enforcing strict existence checks.
- `write_to_file` relies on `ensure_directory_exists` to handle parent directories; failure in directory creation results in `sys.exit(1)`.
- `resolve_path_and_get_content` has a strict resolution order: User Directory $\rightarrow$ Direct Path $\rightarrow$ Empty String.
- The logging functions (`log`, `debug`, `error`) rely on global state variables (`ACTIVE_LOG_FILENAME`, `LOCK_LOG`, etc.) being correctly set by the main application flow.
- `get_formatted_text` assumes `Color` object from `ai.color` is available and correctly defined for ANSI codes.

## Configuration
- `LOCK_LOG`: Controls whether messages are printed to console when logging is active. Default: `False`.
- `LOCK_DEBUG`: Controls whether debug messages are printed to console when logging is active. Default: `True`.
- `ACTIVE_ERROR_FILENAME`: Controls the filename for persistent error logging. Default: `None`.
- `SESSION_ERROR_FILENAME`: Controls the filename for persistent session error logging. Default: `None`.
- `ACTIVE_LOG_FILENAME`: Controls the filename for persistent general log writing. Default: `None`.
- `SESSION_LOG_FILENAME`: Controls the filename for persistent session log writing. Default: `None`.
- `ALLOW_CLEAR_CONSOLE`: Controls whether console clearing is permitted. Default: `False`.
