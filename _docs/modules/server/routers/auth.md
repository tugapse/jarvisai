## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **auth.py** | [modules/server/routers/auth.py](/modules/server/routers/auth.py) |

This component defines the API endpoints and dependencies for device authentication and management within the application. It handles the lifecycle of device pairing, including initiation, completion, and subsequent device interaction via authenticated requests. Its primary responsibility is to enforce device-specific authorization across protected routes.

This router acts as the primary controller layer for authentication services. It relies heavily on the `AuthService` imported from [ai.modules.server.services.auth](/ai/modules/server/services/auth.md) to perform business logic like authentication, pairing, and revocation. It integrates FastAPI's dependency injection system to ensure that every protected request is validated against a known, paired device.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `PairStart` | Class | Data model for initiating a device pairing process, requiring a `device_name`. |
| `PairFinish` | Class | Data model for completing a pairing, requiring a `pairing_id` and a verification `code`. |
| `require_device` | Function | FastAPI dependency that authenticates the requesting device using cookies, headers, and IP address. Returns the authenticated device dictionary or raises an HTTP exception. |
| `pair_start` | Function | Endpoint handler to initiate the pairing sequence for a specified device name. |
| `pair_finish` | Function | Endpoint handler to finalize the pairing using a code, setting a session cookie upon success. |
| `me` | Function | Endpoint handler that returns the public profile information for the currently authenticated device. |
| `logout` | Function | Endpoint handler that revokes the current device's session and clears the associated cookie. |
| `devices` | Function | Endpoint handler that lists all devices associated with the currently authenticated device. |
| `revoke` | Function | Endpoint handler that allows the authenticated device to revoke another specified device ID. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system uses dependency injection (`require_device`) to wrap protected routes, ensuring that the `AuthService` is called to validate credentials (via cookies, headers, and IP). Pairing involves a two-step process: `pair_start` generates a temporary code, and `pair_finish` validates that code to issue a session cookie. Device management endpoints utilize the `AuthService` to interact with the device registry.
- **Side Effects:** The code interacts with the network via HTTP requests/responses. It mutates external state by setting or deleting HTTP cookies (`response.set_cookie`, `response.delete_cookie`) and calls methods on the `AuthService` which manages the device state.
- **Error Handling:** The code extensively uses `try...except AuthError` blocks to catch service-level authentication failures and translates them into appropriate HTTP exceptions (`HTTPException`) with status codes derived from the `AuthError` object.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `typing`, `fastapi`, `pydantic`
- **Internal:** [ai.modules.server.services.auth](/ai/modules/server/services/auth.md)