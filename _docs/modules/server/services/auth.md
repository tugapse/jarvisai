## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AuthService | /modules/server/services/auth.py |

This component is responsible for managing all security aspects of the server, including device pairing, request authentication, network validation, and rate limiting. Its primary responsibility is to ensure that only trusted, authenticated clients can access protected server routes, enforcing strict security protocols like requiring a specific header (`X-Jarvis-Client`) for state-changing requests originating from cookies.

It functions as a core service layer within the application architecture, sitting between the request handling logic and the persistent storage mechanisms. It relies on [DirectoryManager](/modules/server/services/directory_manager.md) for file path resolution and utilizes [TotpGuard](/modules/server/services/totp.md) for time-based authentication checks, while managing device state via the [DeviceStore](/modules/server/services/auth.py.md) class.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AuthError` | Class | Custom exception raised when a request is refused, carrying an HTTP status code and detail message. |
| `_hash` | Function | Computes the SHA-256 hash of a given token string. |
| `DeviceStore` | Class | Manages the persistence and retrieval of paired devices from a JSON file, ensuring thread-safe access. |
| `AuthService` | Class | Orchestrates the entire authentication flow, handling pairing, token validation, network checks, and rate limiting. |
| `owner_key` | Function | Generates a short, fixed-length hash key derived from a client ID, used for session file identification. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `AuthService` implements a multi-stage authentication process. Pairing involves generating a temporary, time-limited code, which is then exchanged for a long-lived, hashed token stored in `DeviceStore`. Subsequent requests are validated by checking the token against the stored hashes, verifying the client's IP against configured trusted networks, and enforcing rate limits based on IP address. Token renewal is handled periodically to refresh the device's expiry time.
- **Side Effects:** The code extensively interacts with the filesystem for persistence (reading/writing `devices.json` via `DeviceStore.save()`, writing audit logs to `server_audit.log`). It also uses `func.out` to print pairing codes to the terminal.
- **Error Handling:** The system uses the custom `AuthError` exception for immediate request rejection (e.g., 401 Unauthorized, 403 Forbidden, 429 Too Many Requests). `DeviceStore._load` handles `FileNotFoundError` gracefully by returning an empty dictionary. Rate limiting uses a `deque` structure to track timestamps and enforce the `FAILURES_PER_MINUTE` limit.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramSetting.SERVER_TRUSTED_NETWORKS` — Defines the list of IP address ranges considered trusted for accessing protected routes. Defaults to a predefined list including local and private LAN ranges.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `hmac`, `ipaddress`, `json`, `os`, `secrets`, `threading`, `time`, `uuid`, `collections.defaultdict`, `collections.deque`, `typing`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.config](/ai/config.py), [ai.services.directory_manager](/ai/services/directory_manager.md), [ai.modules.server.services.totp.TotpGuard](/ai/modules/server/services/totp.md).