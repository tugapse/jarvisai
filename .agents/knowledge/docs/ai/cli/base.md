# Base CLI Components (`src/ai/cli/base.py`)

This file defines the shared structure, default values, and argument parsing utilities for the entire command-line interface.

## Look here to
- How do I define common options like `--msg` or `--model` for a new sub-command?
- Where are the global default values for arguments like `local` or `print_debug` stored?
- How do I create a custom help formatter for my command group?
- What is the correct way to register a new sub-command using `add_command`?

## Not here
- Specific logic for how a command executes: handled by command modules (e.g., in `ai/cli/__init__.py`).
- The actual implementation of color codes: defined in `ai/color.py` ([ai/color.md]).
- The top-level entry point logic: managed by the main CLI runner (likely in `ai/cli/__init__.py`).

## How it works
### Initializing the Parser Structure
1. `common_parent()` creates a base `argparse.ArgumentParser` instance, which is configured to suppress argument defaults (`argument_default=SUPPRESS`) and calls `add_common_options` to populate it with shared arguments.
2. `add_common_options(parser)` populates the parent parser with groups for "MESSAGE & MODEL", "FILES & CONTEXT", and "OUTPUT & DEBUG", defining arguments like `--msg`, `--model`, `--file`, and `--print-log`.
3. `add_command(subparsers, ...)` uses the `JarvisHelpFormatter` to create a specific sub-command parser, ensuring it inherits the parent's options and uses `SUPPRESS` for its own defaults.
4. `add_actions(parser, ...)` is used to create nested sub-parsers (actions) within a command structure.

## Changing it
### Adding a new global option
1. Modify the `DEFAULTS` dictionary in `src/ai/cli/base.py` to include the new option's default value.
2. Update `add_common_options` in `src/ai/cli/base.py` to add the new argument definition to the appropriate argument group.

### Creating a new sub-command
1. Call `add_command` when setting up the main parser, providing the desired name, help text, and optionally passing a `parents` parser (e.g., `common_parent()`).
2. Ensure the new command module correctly uses the arguments defined in `DEFAULTS` after parsing.

## Contracts & pitfalls
- All options in the parser tree must use `default=argparse.SUPPRESS` to prevent sub-command defaults from overriding parent values.
- The `DEFAULTS` dictionary must be kept in sync with the arguments added in `add_common_options` for correct post-parsing initialization.
- `JarvisHelpFormatter` is configured with a fixed `max_help_position=46` and `width=110`.
- The `common_parent` parser is designed to be used as a parent for sub-commands that need access to shared options.

## Configuration
No configuration.
