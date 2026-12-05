# Launcher (`ai/system_service/launcher.py`)

This file is responsible for determining the correct executable command and environment setup required to start the JARVIS service, whether it is running as a frozen executable or a standard Python script.

## Look here to
- determine the absolute path to `ai/main.py` for service startup
- find the command list used when running the service in a non-frozen environment
- configure the `Launch` object for a service run command
- check if the current execution environment is a frozen executable
- identify which environment variables must be explicitly passed to the service process

## Not here
- The core logic of the JARVIS service itself: found in [ai/main.md](/ai/main.md).
- The definition of the service run command arguments: handled by the `Launch` dataclass structure.
- The specific environment variables that are passed through: defined in `ENV_PASSTHROUGH`.

## How it works
### Determining the base command
1. `base_command` checks `is_frozen()`: if true, it returns `[sys.executable]`.
2. If not frozen, it calls `interpreter` to get the correct Python executable path, then returns `[interpreter(...), "-X", "faulthandler", main_script()]`.

### Launching the service
1. `service_launch` determines the root directory, defaulting to `AI_ASSISTANT_DIRECTORY` from the environment or `None`.
2. It constructs the command by appending `["service", "run"]` to the result of `base_command`.
3. It filters environment variables using `ENV_PASSTHROUGH` to build the `environment` dictionary for the `Launch` object.
4. It returns a fully populated `Launch` object.

### Starting the server command
1. `server_command` calls `base_command` (without `windowless=True`) and appends `["server"]` to define the command for a plain `ai server` execution.

## Changing it
### Modifying environment variables passed to the service
1. Update the `ENV_PASSTHROUGH` tuple to include new system variables that the service must inherit.
2. Ensure the new variable is present in the calling context if it is required for the service to function.

### Changing the service root directory source
1. Modify `service_launch` to change the default source for `root` if `environ.get("AI_ASSISTANT_DIRECTORY")` is not set.

## Contracts & pitfalls
- The service assumes an absolute path for the interpreter and `ai/main.py` because it starts without a shell or venv.
- `service_launch` defaults to using `windowless=True` when constructing the service command.
- `ENV_FILE_VARS` lists credentials that are *never* copied automatically; they must be sourced externally.
- The `Launch` object's `command` property correctly combines the executable and arguments.

## Configuration
ENV_PASSTHROUGH: A tuple of environment variable names (`PATH`, `LD_LIBRARY_PATH`, etc.) that are copied to the service environment if they exist in the current process's environment.
ENV_FILE_VARS: A tuple of credential variable names (`GEMINI_API_KEY`, `OPENAI_API_KEY`, etc.) that must be explicitly provided to the service environment.
RUNTIME_ENV: A dictionary containing hardcoded environment settings (`TQDM_DISABLE`, `PYTHONUNBUFFERED`, etc.) applied to all service runs.
