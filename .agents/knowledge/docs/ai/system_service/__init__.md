# System Service Initialization (`ai/system_service/__init__.py`)

This file is responsible for determining and returning the correct platform-specific backend implementation for running the AI server as a background service.

## Look here to
- How do I get the correct service backend for my current operating system?
- What is the supported platform for running the `ai service`?
- Where is the `SystemdUserBackend` instantiated for Linux?
- How is the `WindowsTaskBackend` initialized, especially regarding the `root` path?

## Not here
- The specific implementation details of the Linux service runner: see [ai/system_service/systemd.md](/ai/system_service/systemd.md).
- The specific implementation details of the Windows task runner: see [ai/system_service/windows_task.md](/ai/system_service/windows_task.md).
- Definitions for `ServiceBackend`, `ServiceError`, and `ServiceStatus`: see [ai/system_service/base.md](/ai/system_service/base.md).

## How it works
### Determining the Service Backend
1. The function `get_backend` is called, receiving an optional `root` path and defaulting the `platform` to `sys.platform`.
2. It checks if `platform` starts with "linux"; if true, it imports and returns an instance of `SystemdUserBackend`.
3. It checks if `platform` is exactly "win32"; if true, it imports and returns an instance of `WindowsTaskBackend` initialized with the provided `root`.
4. If neither condition is met, it raises a `ServiceError` indicating the platform is unsupported.

## Changing it
### Adding support for a new platform (e.g., "darwin")
1. Modify `get_backend` to include a check for the new platform string.
2. Import the corresponding backend implementation (e.g., `DarwinBackend`) from its appropriate module.
3. Return an instance of the new backend, ensuring it adheres to the `ServiceBackend` contract defined in [ai/system_service/base.md](/ai/system_service/base.md).

## Contracts & pitfalls
- The function `get_backend` strictly requires the platform to be either Linux or Windows to avoid raising `ServiceError`.
- The `WindowsTaskBackend` constructor accepts an optional `root` parameter which must be handled correctly by the backend implementation.
- The service is designed to always start the `ai server` with no model loaded.

## Configuration
No configuration.
