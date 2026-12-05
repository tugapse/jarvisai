# Auth Router (`src/ai/modules/server/routers/auth.py`)

This file defines the API routes under `/api/v1/auth` responsible for device pairing, authentication checks, listing, and revoking device sessions.

## Look here to
- How to start a new device pairing session using `pair_start`?
- Where is the dependency `require_device` used to protect routes?
- How to complete a pairing using `pair_finish` and set the session cookie?
- How to revoke a device session via the `/logout` or `/devices/{device_id}` endpoints?
- What are the required headers/cookies for authentication checks (`require_device`)?

## Not here
- The core logic for authentication, pairing, and device management: located in `ai/modules/server/services/auth.md`.
- The definition of the `AuthService` class: located in `ai/modules/server/services/auth.md`.
- General API structure or application setup: located in `ai/__init__.md`.

## How it works
### Starting Pairing
1. Client sends a POST request to `/api/v1/auth/pair/start` with a `PairStart` payload.
2. `_auth(request)` retrieves the configured `AuthService` from `request.app.state`.
3. `_auth(request).start_pairing()` is called using the device name and client IP (`_ip(request)`).
4. The result is returned directly.

### Finishing Pairing and Setting Cookie
1. Client sends a POST request to `/api/v1/auth/pair/finish` with a `PairFinish` payload.
2. `_auth(request)` retrieves the `AuthService`.
3. `_auth(request).finish_pairing()` is called with the pairing ID, code, and client IP.
4. If successful, the response cookie is set using `response.set_cookie` with `COOKIE_NAME`, the returned token, and `DEVICE_TTL`.
5. The public device information is returned, optionally including the token if `payload.return_token` is true.

### Accessing Protected Routes (e.g., `/me`)
1. A request hits a protected route, invoking `require_device`.
2. `require_device` calls `_auth(request).authenticate()` using headers, cookies, and IP.
3. If `AuthError` occurs, an `HTTPException` is raised.
4. If successful, the authenticated device object is attached to `request.state.device` and returned as the dependency argument.

### Revoking Device Session
1. For `/logout`, `_auth(request).revoke()` is called using the device ID from the authenticated device object.
2. `response.delete_cookie` is called to clear the session cookie.
3. For `/devices/{device_id}`, `_auth(request).revoke()` is called using the provided `device_id` and the authenticated device's ID.

## Changing it
### Modifying Pairing Start Logic
1. Update the `PairStart` Pydantic model if new device name fields are required.
2. Modify the `pair_start` endpoint logic if the call to `_auth(request).start_pairing` needs different parameters or error handling.
3. Ensure the service layer in `ai/modules/server/services/auth.py` supports the new input structure.

### Changing Cookie Handling for Pairing Finish
1. Update `DEVICE_TTL` in `ai/modules/server/services/auth.py` to change session duration.
2. Modify the `pair_finish` endpoint to change cookie attributes (e.g., `samesite`, `secure`) or the logic for when `payload.return_token` is honored.

## Contracts & pitfalls
- `require_device` relies on `request.app.state.auth` being correctly initialized; otherwise, it raises a 503 error.
- The `_auth` helper assumes the `AuthService` instance retrieved from `request.app.state` has the expected methods (`authenticate`, `start_pairing`, etc.).
- `pair_finish` sets the session cookie using `httponly=True` and `samesite="strict"`, which must be respected by clients.
- The `revoke` calls rely on the device ID being present and valid within the authenticated `device` object.

## Configuration
No configuration.
