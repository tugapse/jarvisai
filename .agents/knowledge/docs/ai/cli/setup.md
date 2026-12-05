# ai/cli/setup.py (`src/ai/cli/setup.py`)

This file registers the `ai install` and `ai config` subcommands for the CLI, handling engine installation and configuration resets.

## Look here to
- How do I trigger the engine installation process via the CLI?
- Where is the logic for resetting `config.json` located?
- How can I modify the behavior of `ai install` when running as a frozen executable?
- What are the paths used to locate the engine installer script?

## Not here
- The definition of the `SUPPRESS` constant: found in [ai/cli/base.md](/ai/cli/base.md).
- The core logic for engine installation itself: handled by `install_engines.py` script called by `install`.
- The structure of the AI folder configuration: related to `AI_ASSISTANT_DIRECTORY` mentioned in the `config` command description.

## How it works
### Registering CLI Commands
1. The `register` function calls `add_command` to register the `install` command, setting `install=True` in its defaults.
2. It then registers the `config` command, which uses `add_actions` to create a sub-command group.
3. The `reset` sub-command under `config` is registered, setting `overwrite_config=True`.
4. The `add_legacy` function allows adding `--install` and `--overwrite-config` arguments to a parser.

### Handling Engine Installation (`install` function)
1. The `install` function checks if `args.install` is true.
2. It determines `project_root` based on whether the script is frozen (`sys.executable`) or running normally (`Path(__file__).resolve().parents[3]`).
3. It verifies the existence of `scripts/install_engines.py` within `project_root`.
4. If frozen, it checks for the virtual environment Python executable (`.venv/Scripts/python.exe`) and executes `installer_path` using `subprocess.run` with `check=True`.
5. If not frozen, it uses `importlib.util` to load and execute `installer_module` from `installer_path`, calling `installer_module.main_menu()`.
6. In both successful paths, `sys.exit(0)` is called.

## Changing it
### Modifying Engine Installation Path
1. Locate the `install` function in `src/ai/cli/setup.py`.
2. Change the path construction for `installer_path` if the script location changes.
3. If changing the logic for finding the project root, ensure the fallback path (`Path(__file__).resolve().parents[3]`) aligns with the repository structure.

### Altering Configuration Reset Behavior
1. Modify the `register` function in `src/ai/cli/setup.py`.
2. Adjust the description or arguments for the `config` command or its `reset` sub-command.
3. If the reset logic needs to change, the implementation within the `reset` action handler (not shown here) must be updated, but the CLI entry point is defined here.

## Contracts & pitfalls
- The `install` function relies on the existence of `scripts/install_engines.py` relative to the project root.
- When running as a frozen executable, the function strictly requires the `.venv` to exist at the expected path before running the installer.
- The `install` function uses `sys.exit(0)` upon completion, meaning it is a terminal command execution point.
- The `install` function relies on `ai.functions.out` for output during the non-frozen execution path.

## Configuration
No configuration.
