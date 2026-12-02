## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AuthRouter | /ai/modules/server/routers/auth.py |

This component defines the API endpoints responsible for managing device authentication and pairing within the system. It handles the lifecycle of a device connection, including initiating pairing, completing the pairing process, retrieving device information, and revoking access. Its primary responsibility is to act as the secure gateway for device interactions.

This router integrates with the core authentication logic provided by [AuthService](/ai/modules/server/services/auth.md). It leverages FastAPI's dependency injection system, notably the `require_device` dependency, to ensure that all protected routes are validated against an active, paired device before execution. It serves as the public interface layer for device management services.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PairStart` | Class | Data model for initiating a pairing sequence, requiring a `device_name`. |
| `PairFinish` | Class | Data model for completing a pairing sequence, requiring a `pairing_id` and a verification `code`. |
| `pair_start` | Function | POST endpoint to initiate device pairing. Returns pairing details. |
| `pair_finish` | Function | POST endpoint to finalize pairing using a code. Sets session cookies upon success. |
| `me` | Function | GET endpoint to retrieve details of the currently authenticated device. |
| `logout` | Function | POST endpoint to revoke the current device's session and clear the associated cookie. |
| `devices` | Function | GET endpoint to list all devices associated with the current authenticated device. |
| `revoke` | Function | DELETE endpoint to explicitly revoke a specific device ID. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The router functions act as controllers, delegating core business logic (starting, finishing, listing, revoking) to the `AuthService` instance obtained via the `_auth` dependency. The `require_device` dependency orchestrates the authentication flow by extracting credentials from headers and cookies, calling `AuthService.authenticate()`, and attaching the resulting device object to the request state.
- **Side Effects:** The component interacts with the HTTP response object (`Response`) to set or delete session cookies, which constitutes a side effect on the client state. It also calls methods on the `AuthService` which may involve external state changes (e.g., database writes for pairing/revocation).
- **Error Handling:** It explicitly catches `AuthError` exceptions thrown by the `AuthService` and translates them into appropriate HTTP exceptions (`HTTPException`) with the correct status code and detail message.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`, `fastapi`, `pydantic`
- **Internal:** [AuthService](/ai/modules/server/services/auth.md)
