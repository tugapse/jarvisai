# ai/system_service/__init__.py

This file is responsible for determining and returning the correct platform-specific backend implementation for running the AI service (e.g., systemd on Linux, Task Scheduler on Windows).

## Look here to
- How do I get the correct service backend for the current operating system?
- What is the supported platform for running the `ai service`?
- How do I handle unsupported operating systems when initializing the service?

## Not here
- The specific implementation details of the Linux service: see [ai/system_service/systemd.md](/ai/system_service/systemd.md).
- The specific implementation details of the Windows service: see [ai/system_service/windows_task.md](/ai/system_service/windows_task.md).
- The definitions of `ServiceBackend`, `ServiceError`, or `ServiceStatus`: see [ai/system_service/base.md](/ai/system_service/base.md).

## How it works
### Determining the Service Backend
1. `get_backend` is called, receiving an optional `root` path and defaulting `platform` to `sys.platform`.
2. The code checks if `platform` starts with "linux"; if true, it instantiates and returns `SystemdUserBackend` from `ai.system_service.systemd`.
3. The code checks if `platform` is "win32"; if true, it instantiates and returns `WindowsTaskBackend` from `ai.system_service.windows_task`, passing the provided `root`.
4. If neither condition is met, a `ServiceError` is raised indicating the platform is unsupported.

## Changing it
### Adding support for a new OS
1. Modify `get_backend` to check for the new platform string.
2. Import the corresponding backend class from the new platform's module (e.g., `from ai.system_service.new_os import NewOsBackend`).
3. Add a conditional branch in `get_backend` to instantiate and return `NewOsBackend()`.

## Contracts & pitfalls
- The function `get_backend` strictly supports only "linux" and "win32" platforms; any other platform will raise `ServiceError`.
- The `WindowsTaskBackend` constructor accepts an optional `root` argument which must be handled correctly by the backend implementation.

## Configuration
No configuration.
