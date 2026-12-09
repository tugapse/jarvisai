# ConfigHelper (`src/ai/services/config_helper.py`)

This file provides the `CliConfig` class responsible for applying settings parsed from command-line arguments into the central `ProgramConfig` object.

## Look here to
- How to override the model configuration name via CLI arguments
- Where to set the system prompt file path using `--system` or `--system-file`
- How to force the use of a local server via the `--local` flag
- How to control logging verbosity (`--print-log`, `--print-debug`) from the command line

## Not here
- The definition or structure of `ProgramConfig` itself ([ai/config.md](/ai/config.md)).
- The core logic for logging or debugging functions ([ai/functions.md](/ai/functions.md)).
- The parsing mechanism for command-line arguments (handled externally).

## How it works
### Applying CLI arguments to config
1. Check if `args` is provided; if not, exit the function immediately.
2. If `args.model` exists, update `ProgramConfig` using `ProgramSetting.MODEL_CONFIG_NAME`.
3. If `args.local` is true, update `ProgramConfig` using `ProgramSetting.USE_LOCAL_SERVER` to "never".
4. If `args.system` exists, construct a potential file path using `ProgramSetting.PATHS_SYSTEM_TEMPLATES` or a default root path; if the file exists, update `ProgramSetting.SYSTEM_PROMPT_FILE`; otherwise, call `func.error` and exit.
5. If `args.system_file` exists, check if the provided path exists; if so, update `ProgramSetting.SYSTEM_PROMPT_FILE`; otherwise, call `func.error` and exit.
6. Check for `args.print_log` and update `ProgramSetting.PRINT_LOG` if present.
7. Check for `args.print_debug` and update `ProgramSetting.PRINT_DEBUG` if present.
8. Check for `args.no_out` and update `ProgramSetting.PRINT_OUTPUT` based on its boolean state.
9. Finally, set global flags in `func` based on the resulting `ProgramConfig` values: `func.LOCK_LOG` and `func.LOCK_DEBUG`.

## Changing it
### Modifying how `--local` affects configuration
1. Locate `CliConfig.apply_cli_args_to_config` in this file.
2. Change the condition `if getattr(args, "local", False):` to check for a different argument or condition.
3. Adjust the setting applied: `config.set(ProgramSetting.USE_LOCAL_SERVER, "never")`.
4. Ensure any downstream logic relying on `ProgramSetting.USE_LOCAL_SERVER` is updated if the value changes.

### Adding support for a new CLI flag (e.g., `--timeout`)
1. Define the new argument in the external argument parser (not in this file).
2. Add a new conditional block in `CliConfig.apply_cli_args_to_config` checking for the new argument (e.g., `if hasattr(args, "timeout") and args.timeout is not None:`).
3. Determine the appropriate `ProgramSetting` key for the timeout.
4. Call `config.set(NewSetting, args.timeout)` and log the change using `func.debug`.

## Contracts & pitfalls
- The function relies on `ProgramConfig` having a `set()` method that correctly updates internal state.
- If `--system` is used, the system prompt file must exist relative to the path derived from `ProgramSetting.PATHS_SYSTEM_TEMPLATES` or the root directory, or the program will exit with an error.
- The final values of `func.LOCK_LOG` and `func.LOCK_DEBUG` are derived from the *final* state of `ProgramConfig` after all CLI overrides are applied.
- The logic for `PRINT_OUTPUT` inverts the meaning of `args.no_out` (`config.set(ProgramSetting.PRINT_OUTPUT, not args.no_out)`).

## Configuration
No configuration.
