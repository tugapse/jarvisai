# ServiceBackend Interface (`ai/system_service/base.py`)

This file defines the abstract interface, `ServiceBackend`, that all platform-specific implementations must adhere to for managing the Brain Server lifecycle on different operating systems.

## Look here to
- Implement a new platform backend (e.g., for Windows or macOS) that conforms to the `ServiceBackend` contract.
- Understand the required methods for checking the current state of a service using `status()`.
- Determine how to execute arbitrary platform commands and handle failures using `run()`.
- Find the contract for generating service definitions (like systemd unit files) via `render()`.

## Not here
- The concrete implementation of the service definition structure: this is handled by the `Launch` object from [ai/system_service/launcher.md](/ai/system_service/launcher.md).
- The specific logic for running commands: the default implementation uses `subprocess.run`, but this can be overridden via the `runner` argument in `__init__`.
- The definition of the service status fields: these are encapsulated in the `ServiceStatus` dataclass.

## How it works
### Service Execution Flow
1. A concrete `ServiceBackend` instance is created, optionally accepting a custom `Runner` callable.
2. The `run(command, check)` method executes the command using `self._runner`.
3. If `check` is true and the command returns a non-zero exit code, a `ServiceError` is raised, capturing stderr/stdout.
4. Abstract methods like `install()`, `start()`, `stop()`, and `status()` must be implemented by the concrete backend to fulfill the service management contract.

### Restart Flow
1. The `restart()` method is called on the backend instance.
2. It first calls `self.stop()`.
3. It then calls `self.start()`.

## Changing it
### Implementing a New Platform Backend
1. Inherit from `ServiceBackend`.
2. Define the static `kind` attribute to identify the backend (e.g., "systemd user service").
3. Implement all abstract methods: `available()`, `render()`, `install()`, `uninstall()`, `start()`, `stop()`, `enable()`, `disable()`, `status()`, and `logs()`.
4. If custom command execution logic is needed, override `__init__` to pass a custom `Runner` callable to the parent constructor.

## Contracts & pitfalls
- The `ServiceBackend` must implement all abstract methods (`available`, `render`, `install`, `uninstall`, `start`, `stop`, `enable`, `disable`, `status`, `logs`).
- `run()` raises `ServiceError` if `check=True` and the command fails; this must be handled by callers expecting service failures.
- The `ServiceStatus` structure must accurately reflect the platform's state; the `state` field must use the platform's specific terminology.
- `render()` must return the definition string without performing installation.

## Configuration
No configuration.
