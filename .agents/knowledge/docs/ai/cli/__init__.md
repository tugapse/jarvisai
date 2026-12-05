# ai/cli/__init__.py (`src/ai/cli/__init__.py`)

This file initializes and manages the entire JARVIS command-line interface structure, handling command registration, default argument merging, and execution flow orchestration.

## Look here to
- How do I register a new command group (e.g., `ai/cli/new_group.py`)?
- Where is the list of all available command groups defined and ordered?
- How do I implement pre-model or post-model execution hooks for a command group?
- How are legacy top-level flags (like `--agent`) processed and warned about?
- What is the entry point for parsing command line arguments?

## Not here
- The specific definition of a command group's sub-commands and options: defined in individual modules like [ai/cli/agent.md](/ai/cli/agent.md).
- The logic that acts on the parsed arguments: handled by [ai/cli_args.md](/ai/cli_args.md).
- The formatting used for help messages: defined in [ai/cli/base.md](/ai/cli/base.md).

## How it works
### Building the Argument Parser
1. `build_parser` creates the main `argparse.ArgumentParser` using `JarvisHelpFormatter`.
2. It adds general options (`-h`, `-v`, `--show-logo`).
3. It initializes subparsers using `common_parent()`.
4. It iterates through `COMMAND_MODULES`, calling `module.register(subparsers, parent)` for each module to define its commands.
5. `add_common_options(parser)` applies shared options.
6. It iterates through `COMMAND_MODULES` again, calling `module.add_legacy(parser)` to include old flags.

### Parsing Arguments
1. `parse_args` retrieves command line arguments (`sys.argv[1:]` or provided `argv`).
2. It calls `build_parser` to create the parser.
3. It calls `parser.parse_args(argv)` to get the initial `args`.
4. It merges all `DEFAULTS` from `COMMAND_MODULES` into `args` if the attribute is missing.
5. If `warn` is true, it calls `warn_legacy` after determining which legacy flags were used via `_legacy_used`.

### Running Maintenance Hooks
1. `run_maintenance` iterates through `COMMAND_MODULES` and executes any functions defined in `module.MAINTENANCE`. Each handler returns when it handles the run.
2. `run_after_model` iterates through `COMMAND_MODULES` and executes any functions defined in `module.AFTER_MODEL` after the model is loaded.

## Changing it
### Adding a new command group
1. Create a new file, e.g., `ai/cli/new_group.py`.
2. In `new_group.py`, define `DEFAULTS`, `LEGACY`, and implement `register(subparsers, parent)` to define sub-commands.
3. Add the new module to the `COMMAND_MODULES` list in `src/ai/cli/__init__.py`.

### Implementing pre-model setup logic
1. In the target command module (e.g., `ai/cli/knowledge.py`), define a function matching the signature `fn(prog, args, directory_manager)`.
2. Assign this function to the `MAINTENANCE` attribute of that module.

## Contracts & pitfalls
- All command modules must define `DEFAULTS` (a dictionary) and implement `register(subparsers, parent)` to function correctly.
- `COMMAND_MODULES` dictates the order of commands in help output and the order of default argument merging.
- Legacy flags are processed by `_legacy_used` based on token position relative to the command name, which can be brittle if argument structure changes.
- `MAINTENANCE` handlers must return when they successfully handle the run, otherwise subsequent handlers in the list will also run.

## Configuration
No configuration.
