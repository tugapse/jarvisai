# Launcher (`ai/system_service/launcher.py`)

This file determines the exact command line invocation required to start the AI service, handling differences between frozen executables, standard Python runs, and platform-specific requirements.

## Look here to
- determine the correct executable path for a windowless service start on Windows
- construct the full command list for running the service via `ai service run`
- find the default root directory used when launching the service
- see which environment variables are passed through to the running service process
- identify the command used to start the AI server component

## Not here
- The core logic of the AI service itself: found in [ai/main.md](/ai/main.md).
- The definition of the AI service command structure: found in [ai/__init__.md](/ai/__init__.md).
- The specific credentials or API keys: these are read from the environment, not defined here.

## How it works
### Constructing the base command
1. `base_command` is called to generate the initial command list, which depends on `is_frozen()`.
2. If frozen, the command is simply `[sys.executable]`.
3. If not frozen, `interpreter` is called to find the correct Python executable (potentially `pythonw.exe` on Windows for windowless operation), and the command becomes `[interpreter(), "-X", "faulthandler", main_script()]`.
4. `main_script` resolves the path to `ai/main.py` relative to the current file's location.

### Launching the service definition
1. `service_launch` is called to create a `Launch` object.
2. It determines the `root` directory, prioritizing the input `root` argument, then falling back to `AI_ASSISTANT_DIRECTORY` from the environment.
3. It constructs the final command by appending `["service", "run"]` to the result of `base_command`.
4. It filters environment variables, passing only those listed in `ENV_PASSTHROUGH` that are present in the input environment.

### Starting the server component
1. `server_command` is called to generate the command for starting the server.
2. It uses `base_command` but explicitly calls it with `windowless=False` to ensure a console window is opened if necessary.

## Changing it
### Modifying environment variables passed to the service
1. Update the `ENV_PASSTHROUGH` tuple to include new system environment variables that the service needs access to.
2. Ensure the new variable is correctly checked for existence in the input `environ` dictionary within `service_launch`.

### Changing the default root directory source
1. Modify `service_launch` to check a different environment variable (e.g., `NEW_AI_ROOT`) instead of `AI_ASSISTANT_DIRECTORY` when determining the `root`.
2. Update the logic to handle the new variable's expansion if necessary.

## Contracts & pitfalls
- The service assumes that `ai/main.py` is accessible via the path resolved by `main_script()`.
- The `Launch` object's `command` property must be used to execute the service; do not manipulate the internal `executable` and `arguments` lists directly.
- The service relies on `AI_ASSISTANT_DIRECTORY` being set in the environment if no `--root` is provided during launch.
- `ENV_PASSTHROUGH` variables are copied verbatim; changes to their expected format must be reflected in the calling environment.

## Configuration
No configuration.
