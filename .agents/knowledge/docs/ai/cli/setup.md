# ai/cli/setup.py (`src/ai/cli/setup.py`)

This file registers the `ai install` and `ai config` commands for the CLI, managing optional engine installations and configuration resets.

## Look here to
- How do I trigger the engine installation process using `ai install`?
- Where is the logic for resetting `config.json` located?
- How can I modify the behavior when running `ai install` from a frozen executable versus a standard Python environment?
- What are the paths expected for the engine installer script and the virtual environment?

## Not here
- The definition of the `SUPPRESS` constant: found in [ai/cli/base.md](/ai/cli/base.md).
- The definition of the `add_actions` utility: found in [ai/cli/base.md](/ai/cli/base.md).
- The core functions used during installation: found in [ai/functions.md](/ai/functions.md).

## How it works
### CLI Command Registration
1. The `register` function uses `add_command` to define the `install` command, which sets `install=True` in its defaults.
2. The `register` function then defines the `config` command, which uses `add_actions` to create a sub-command structure.
3. The `reset` sub-command under `config` is defined, setting `overwrite_config=True`.
4. The `add_legacy` function registers older command-line arguments (`--install`, `--overwrite-config`) onto the main parser.

### Engine Installation Flow (`install` function)
1. The `install` function checks if `args.install` is true.
2. It determines the `project_root` based on whether the script is frozen (`sys.frozen`) or running normally.
3. It verifies the existence of `installer_path` (`project_root / "scripts" / "install_engines.py"`). If missing, it raises `FileNotFoundError`.
4. If frozen, it checks for `venv_python` and executes `subprocess.run` using the virtual environment's Python to run the installer script.
5. If not frozen, it uses `importlib.util` to load the `installer_path` as a module and calls `installer_module.main_menu()`.
6. In both successful paths, `sys.exit(0)` terminates the process.

## Changing it
### Modifying the Engine Installer Path
1. Locate the `install` function in `src/ai/cli/setup.py`.
2. Change the construction of `installer_path` to point to a new script location.
3. Ensure the new path is accessible relative to the project root determined by `project_root`.

### Altering Configuration Reset Behavior
1. Modify the `config` command definition within `register` in `src/ai/cli/setup.py`.
2. Adjust the description or the logic that triggers the reset by changing the `set_defaults(overwrite_config=True)` call or the associated handler logic (if one were present).

## Contracts & pitfalls
- The `install` function relies heavily on `sys.frozen` to determine execution context (frozen vs. standard Python).
- When running from a frozen executable, the script assumes the existence of the `.venv` at `project_root / ".venv"`.
- The `install` function requires `ai.functions` to be available for calling `func.out()`.
- The `install` function explicitly calls `sys.exit(0)` upon completion or error, meaning no further code in the CLI execution chain will run.

## Configuration
No configuration.
