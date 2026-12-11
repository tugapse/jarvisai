# ServiceBackend Interface (`src/ai/system_service/base.py`)

This file defines the abstract interface, `ServiceBackend`, that all platform-specific implementations must adhere to for managing a background service.

## Look here to
- Implement a new platform backend (e.g., for a different OS) by inheriting from `ServiceBackend`.
- Determine the required status information for a service using the `status()` method.
- Find the contract for running arbitrary platform commands using `run()`.
- Understand how the service definition is generated before installation using `render()`.

## Not here
- The concrete implementation of the service definition files (unit files, task XML) is handled by the concrete backend implementation.
- The definition of the `Launch` object used in `render` and `install` is in [ai/system_service/launcher.md](/ai/system_service/launcher.md).
- The structure of the returned status is defined in the `ServiceStatus` dataclass.

## How it works
### Running a Platform Command
1. The `run` method accepts a `command` (Sequence[str]) and an optional `check` flag.
2. It executes the command using `self._runner` (defaulting to `subprocess.run`).
3. If `FileNotFoundError` occurs, it raises `ServiceError`.
4. If `check` is true and `result.returncode` is non-zero, it raises `ServiceError` containing the command and error output.
5. Otherwise, it returns the `subprocess.CompletedProcess` result.

### Service Lifecycle Flow
1. A concrete backend implements `available()` to state if it supports the current environment.
2. If available, the backend implements `render(launch, boot)` to generate the service definition string.
3. The backend implements `install(launch, boot)` to register the definition and return its location.
4. The backend implements `start()` and `stop()` to control the running state.
5. `restart()` is implemented as a convenience method calling `stop()` then `start()`.
6. `enable()` turns on autostart and starts the service immediately.
7. `disable()` turns off autostart and stops the service immediately.
8. `status()` is called to return the current state encapsulated in a `ServiceStatus` object.

## Changing it
### Implementing a New Platform Backend
1. Create a new class inheriting from `ServiceBackend`.
2. Define the static `kind` attribute to identify the backend type.
3. Implement all abstract methods: `available()`, `render()`, `install()`, `uninstall()`, `start()`, `stop()`, `enable()`, `disable()`, `status()`, and `logs()`.
4. If platform-specific command execution is needed, override `__init__` to provide a custom `Runner` callable instead of using the default `subprocess.run`.

## Contracts & pitfalls
- The `ServiceStatus.state` must use the platform's native terminology (e.g., "active", "failed") as defined by the backend implementation.
- `run()` relies on `check=True` to raise `ServiceError` on non-zero exit codes; failure to check will return a non-zero result object.
- `restart()` is a synchronous sequence: `stop()` must complete before `start()` is called.
- `ServiceStatus.details` is a list of `(str, str)` tuples, which must be populated correctly by the backend when reporting state.

## Configuration
No configuration.
