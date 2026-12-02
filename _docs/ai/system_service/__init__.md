## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ai/system_service/__init__.py** | [ai/system_service/__init__.py](/ai/system_service/__init__.py) |

This component is responsible for abstracting the platform-specific logic required to run the "Brain Server" as a persistent background service. Its primary function is to provide a factory method, `get_backend`, that determines and instantiates the correct service backend based on the operating system detected at runtime.

It serves as the entry point for service initialization within the application. It acts as a dispatcher, routing the request to the appropriate platform-specific implementation—either the `SystemdUserBackend` for Linux or the `WindowsTaskBackend` for Windows—thereby decoupling the core service logic from OS-specific deployment mechanisms like `ai/system_service/systemd.md` or `ai/system_service/windows_task.md`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `get_backend(root: Optional[str] = None, platform: str = sys.platform) -> ServiceBackend` | Function | Returns the appropriate platform-specific service backend instance. Raises `ServiceError` if the current platform is not supported (i.e., not Linux or Windows). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `get_backend` function inspects `sys.platform`. If it starts with "linux", it imports and returns an instance of `SystemdUserBackend`. If it is "win32", it imports and returns an instance of `WindowsTaskBackend`. For any other platform, it raises a `ServiceError`.
- **Side Effects:** None, other than runtime introspection of `sys.platform`.
- **Error Handling:** Explicitly raises `ServiceError` if the operating system is not supported by the service implementation.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `sys`, `typing`
- **Internal:** [ai/system_service/base.md](/ai/system_service/base.md), [ai/system_service/systemd.md](/ai/system_service/systemd.md), [ai/system_service/windows_task.md](/ai/system_service/windows_task.md)
