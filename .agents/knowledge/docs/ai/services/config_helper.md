# Config Helper (`src/ai/services/config_helper.py`)

This file provides the `CliConfig` class, which is responsible for reading and applying command-line arguments to modify the central `ProgramConfig` instance.

## Look here to
- How to override the model configuration via the command line?
- Where is the logic to set `USE_LOCAL_SERVER` based on the `--local` flag?
- How to specify the system prompt file using `--system` or `--system-file`?
- What controls the logging verbosity (`PRINT_LOG`, `PRINT_DEBUG`) from the CLI?
- How are the global log and debug flags (`func.LOCK_LOG`, `func.LOCK_DEBUG`) set after CLI parsing?

## Not here
- The definition of `ProgramConfig` or `ProgramSetting`: defined in [ai/config.md](/ai/config.md).
- The implementation of logging or debugging functions: found in [ai/functions.md](/ai/functions.md).
- The main entry point for argument parsing: this file only applies arguments already parsed into an `argparse.Namespace`.

## How it works
### Applying CLI Arguments to Config
1. Check if `args` (the parsed `argparse.Namespace`) is provided; if not, the function returns immediately.
2. If `args.model` exists, set `ProgramSetting.MODEL_CONFIG_NAME` in the `config` object and log the override.
3. If `args.local` is true, set `ProgramSetting.USE_LOCAL_SERVER` to `"never"` and log the override.
4. If `args.system` exists, construct a potential filepath using `config.get(ProgramSetting.PATHS_SYSTEM_TEMPLATES)` or a default path derived from `func.get_root_directory()`. If the file exists, set `ProgramSetting.SYSTEM_PROMPT_FILE` and log; otherwise, call `func.error` and exit with status 1.
5. If `args.system_file` exists, check if the provided filepath exists. If it does, set `ProgramSetting.SYSTEM_PROMPT_FILE` and log; otherwise, call `func.error` and exit with status 1.
6. Check for `args.print_log` and `args.print_debug`; if present, set the corresponding `ProgramSetting` in the `config` object and log the override.
7. Check for `args.no_out`; if present, set `ProgramSetting.PRINT_OUTPUT` to the inverse of `args.no_out` and log the override.
8. Finally, set `func.LOCK_LOG` to the inverse of the configured `PRINT_LOG` and `func.LOCK_DEBUG` to the inverse of the configured `PRINT_DEBUG`.

## Changing it
### Adding a new CLI flag to control a setting
1. Define the new setting key in `ai/config.py` if it doesn't exist.
2. Update the argument parser setup (outside this file) to accept the new flag.
3. Add a new conditional block within `CliConfig.apply_cli_args_to_config` to check for the new argument on `args`.
4. Inside the block, use `config.set(NewSetting, args.new_flag_value)` and call `func.debug()` to record the override.

## Contracts & pitfalls
- The function assumes `config` is a valid, mutable `ProgramConfig` instance.
- If `args.system` is used, the system prompt directory path is derived from `config.get(ProgramSetting.PATHS_SYSTEM_TEMPLATES)` or `func.get_root_directory()`.
- Failure to find a system prompt file specified by `--system` or `--system-file` results in an immediate program exit (sys.exit(1)).
- `func.LOCK_LOG` and `func.LOCK_DEBUG` are set as the *inverse* of the configured `PRINT_LOG` and `PRINT_DEBUG`, respectively.

## Configuration
No configuration.
