## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AuthService | /ai/modules/server/services/auth.py |

This component is responsible for managing all aspects of device authentication and session security for protected server routes. Its primary responsibility includes handling the initial device pairing process, which involves generating and verifying time-sensitive pairing codes. Furthermore, it enforces security policies such as verifying that requests originate from trusted network ranges, checking for rate limiting based on IP address, and ensuring that state-changing requests from cookie-authenticated clients include a specific security header (`X-Jarvis-Client`).

The `AuthService` acts as the central security controller within the application's service layer. It relies on `DirectoryManager` [ai/services/directory_manager.md] to locate necessary file paths for persistent storage. It utilizes `DeviceStore` to manage the state of paired devices, and integrates `TotpGuard` [ai/modules/server/services/totp.md] for time-based authentication checks. It sits between the network ingress and the core business logic, ensuring that only authorized and compliant clients can access protected resources.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AuthError` | Class | Represents a refused request, encapsulating the HTTP status code and a descriptive detail message. |
| `_hash` | Function | Computes the SHA-256 hash of a given token string. |
| `DeviceStore` | Class | Manages the loading, saving, and querying of paired device records from a persistent JSON file. |
| `AuthService` | Class | Orchestrates pairing, authentication, network checks, and rate limiting for all secured endpoints. |
| `owner_key` | Function | Generates a truncated SHA-256 hash of a client ID, used to identify a browser session file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `AuthService` manages device state via `DeviceStore`, which reads/writes device data to a JSON file using file locking (`threading.Lock`) to ensure atomic updates. Pairing involves generating a temporary code, which is validated against attempts and expiry. Authentication validates the provided token against the stored hash, checks network membership, and enforces the presence of the `X-Jarvis-Client` header for non-GET requests when using cookies. Rate limiting uses a sliding window implemented with `collections.deque` per IP address.
- **Side Effects:** The code explicitly writes to the filesystem for device storage (`DeviceStore.save()`) and for security auditing (`self.audit()`). It also interacts with the standard output stream via `func.out()` during pairing announcements.
- **Error Handling:** Custom exceptions (`AuthError`) are raised for authentication failures (401), network restrictions (403), rate limiting (429), and pairing issues (404, 410). The `DeviceStore._load` method catches general exceptions during file reading to prevent application failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramSetting.SERVER_TRUSTED_NETWORKS` — Defines the list of IP address ranges considered trusted for accessing protected routes. Defaults to a predefined list of local and private networks.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `hmac`, `ipaddress`, `json`, `os`, `secrets`, `threading`, `time`, `uuid`, `collections`, `typing`.
- **Internal:** [ai/functions.md], [ai/config.md], [ai/services/directory_manager.md], [ai/modules/server/services/totp.md].
