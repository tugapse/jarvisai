## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| TotpGuard | /src/ai/modules/server/services/totp.py |

This component implements the logic for Time-based One-Time Passwords (TOTP) as defined in RFC 6238. Its primary responsibility is to generate secure, time-sensitive codes used for multi-factor authentication, specifically targeting the approval of sensitive agent tools. It relies on a stored secret key, which is managed securely on the server filesystem.

This module functions as a security service layer within the application architecture. The `TotpGuard` class encapsulates the state management (the secret and the last used counter) and provides methods to both provision (setup) and verify user-provided codes. It interacts with the filesystem to persist the secret, ensuring that client-side components cannot tamper with the authentication mechanism.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `generate_secret()` | Function | Generates a cryptographically secure, random 160-bit secret encoded in base32, suitable for authenticator applications. |
| `code_at(secret: str, counter: int)` | Function | Calculates the specific 6-digit TOTP code for a given secret and time counter. |
| `provisioning_uri(secret: str, account: str = "server", issuer: str = "Jarvis")` | Function | Constructs the standard `otpauth://` URI used by authenticator apps to import the secret. |
| `TotpGuard` | Class | Manages the lifecycle of TOTP verification, including loading the secret from a file, setting up a new secret, and verifying incoming codes against time windows. |
| `TotpGuard.enabled` | Property | Returns `True` if a secret has been successfully loaded from the configured path. |
| `TotpGuard.setup()` | Method | Generates a new secret, writes it to the configured file path with restricted permissions, and returns the newly generated secret string. |
| `TotpGuard.verify(code: Optional[str])` | Method | Checks if the provided code matches the expected TOTP code within the allowed clock drift window, ensuring the code has not been used before. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The core logic revolves around calculating the TOTP code using HMAC-SHA1 over a counter value derived from the current time, adhering to the 30-second step interval. The `TotpGuard` maintains a state (`_last_counter`) to prevent replay attacks by only accepting codes corresponding to a counter value greater than the last accepted one.
- **Side Effects:** The `TotpGuard.setup()` method writes the secret to the filesystem (`self.path`) using restricted permissions (`0o600`). The `TotpGuard._secret()` method reads the secret from the filesystem.
- **Error Handling:** The `TotpGuard._secret()` method catches `FileNotFoundError`, `ValueError`, and `OSError` during file reading, returning `None` if the file cannot be accessed or parsed correctly. The `TotpGuard.verify` method returns `False` if the secret is missing, the code format is incorrect, or if the code does not match any counter within the defined `WINDOW`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `base64`, `hashlib`, `hmac`, `json`, `os`, `secrets`, `struct`, `threading`, `time`, `urllib.parse`
- **Internal:** None
