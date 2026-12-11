# ai/cli/__init__.py (`ai/cli/__init__.py`)

This file initializes the JARVIS command-line interface structure, registering all available command groups and managing argument parsing, default values, and lifecycle hooks.

## Look here to
- How do I register a new command group (e.g., `ai/cli/new_group.py`)?
- Where are the default arguments for all commands consolidated?
- How do I implement pre-model or post-model execution logic for a command group?
- How are legacy top-level flags like `--agent` handled during parsing?
- What is the entry point for parsing command-line arguments?

## Not here
- The specific definition of command sub-commands and their options are in individual modules like [ai/cli/agent.md](/ai/cli/agent.md).
- The structure and definition of default arguments are in [ai/cli/base.md](/ai/cli/base.md) via `DEFAULTS`.
- The logic that consumes the final parsed arguments is in [ai/cli_args.md](/ai/cli_args.md).
- The formatting of help messages is handled by `JarvisHelpFormatter` from [ai/cli/base.md](/ai/cli/base.md).

## How it works
### Building the Parser
1. `build_parser` creates the main `argparse.ArgumentParser` instance, setting up the usage string and formatter.
2. It adds general arguments (`--help`, `--version`, `--show-logo`).
3. It initializes subparsers using `common_parent()` from [ai/cli/base.md](/ai/cli/base.md).
4. It iterates through `COMMAND_MODULES`, calling `module.register(subparsers, parent)` for each module to define its sub-commands.
5. It calls `add_common_options(parser)` from [ai/cli/base.md](/ai/cli/base.md) to add shared options.
6. It iterates through `COMMAND_MODULES` again, calling `module.add_legacy(parser)` to include old flags.

### Parsing Arguments
1. `parse_args` takes optional `argv` and builds the parser using `build_parser`.
2. It calls `parser.parse_args(argv)` to get the initial `args`.
3. It merges all defaults by calling `all_defaults()` and sets any missing attributes on `args` using `copy.copy(value)`.
4. If `warn` is true, it calls `warn_legacy` after determining which legacy flags were used via `_legacy_used`.

### Running Maintenance Hooks
1. `run_maintenance` iterates through `COMMAND_MODULES` and executes any functions defined in `module.MAINTENANCE`. Each handler runs until it returns, signaling completion for that module's hook.
2. `run_after_model` iterates through `COMMAND_MODULES` and executes any functions defined in `module.AFTER_MODEL` once the model is loaded.

## Changing it
### Adding a new command group
1. Create a new file, e.g., `ai/cli/new_group.py`.
2. In `new_group.py`, define `DEFAULTS`, `LEGACY`, and implement `register(subparsers, parent)` to define sub-commands.
3. Add the new module to the `COMMAND_MODULES` list in `ai/cli/__init__.py`.

### Modifying default arguments across all commands
1. Update the `DEFAULTS` dictionary within the relevant module file (e.g., `ai/cli/agent.py`).
2. If the change needs to affect all commands, update the `DEFAULTS` structure in [ai/cli/base.md](/ai/cli/base.md) if it is intended to be a global default.

## Contracts & pitfalls
- Sub-commands and old flags populate the **same** `args` attributes, meaning logic in `ai/cli_args.py` must handle both forms.
- `MAINTENANCE` handlers must return when they handle the run; otherwise, subsequent handlers in the same module will execute.
- `AFTER_MODEL` handlers run only after the model is loaded, which is a specific lifecycle point.
- Legacy flags are only detected if they appear before the command name in `_legacy_used`.

## Configuration
No configuration.
