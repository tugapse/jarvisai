# Auth Router (`src/ai/modules/server/routers/auth.py`)

This file defines the API endpoints for device pairing, authentication checks, device listing, and device revocation under the `/api/v1/auth` prefix.

## Look here to
- How do I start a new device pairing session?
- Where is the logic to verify a pairing code against a device?
- How can I check if a request is authenticated via a paired device?
- Where is the endpoint to list all devices associated with the current authenticated device?
- How do I programmatically revoke a specific device ID?

## Not here
- The core authentication logic (e.g., `authenticate`, `start_pairing`): handled by `ai/modules/server/services/auth.py`.
- The definition of the authentication dependency (`require_device`): uses `ai/modules/server/services/auth.py` for its implementation.
- The structure of the application state where the `AuthService` is stored: managed by the FastAPI application state.

## How it works
### Starting Pairing
1. Client sends `POST` to `/api/v1/auth/pair/start` with `PairStart` payload.
2. `_auth(request)` retrieves the `AuthService` from the request state.
3. `_auth(request).start_pairing(payload.device_name, _ip(request))` is called, which prints a 6-digit code to the server terminal.
4. The result is returned directly.

### Finishing Pairing
1. Client sends `POST` to `/api/v1/auth/pair/finish` with `PairFinish` payload.
2. `_auth(request)` retrieves the `AuthService`.
3. `_auth(request).finish_pairing(payload.pairing_id, payload.code, _ip(request))` is called, returning a `token` and `device` dictionary.
4. The response cookie is set using `response.set_cookie` with `COOKIE_NAME`, `DEVICE_TTL`, and security flags.
5. The public device information (`_public(device)`) is returned, optionally including the `token` if `payload.return_token` is true.

### Accessing Device Information (`/me`)
1. Client sends `GET` to `/api/v1/auth/me`.
2. `require_device` dependency runs, calling `auth.authenticate(...)` to verify the device based on headers/cookies.
3. If successful, the authenticated `device` dictionary is passed to `_public(device)` and returned.

### Revoking Device
1. Client sends `POST` to `/api/v1/auth/logout` (using `require_device`).
2. The response cookie is deleted via `response.delete_cookie`.
3. If the device ID is not `LOCAL_BROWSER_ID`, `_auth(request).revoke(...)` is called to remove the device entry.
4. The result is returned.

### Listing Devices
1. Client sends `GET` to `/api/v1/auth/devices` (using `require_device`).
2. `_auth(request).list_devices(current_id=device["device_id"])` is called and the result is returned.

### Revoking Specific Device
1. Client sends `DELETE` to `/api/v1/auth/devices/{device_id}` (using `require_device`).
2. `_auth(request).revoke(device_id, by=device["device_id"], ip=_ip(request))` is called.
3. The status is returned.

## Changing it
### Modifying Authentication Dependency Logic
1. Update the `require_device` function in this file to change how `auth.authenticate` is called.
2. Ensure the `AuthService` dependency (`_auth`) correctly retrieves the service from `request.app.state`.
3. If the authentication logic changes, verify that the `AuthError` handling correctly maps to HTTP exceptions.

### Changing Pairing Flow Parameters
1. Modify `PairStart` or `PairFinish` Pydantic models to accept new input fields.
2. Update the corresponding endpoint (`pair_start` or `pair_finish`) to use the new fields.
3. If changing `PairFinish`, ensure the logic for setting the cookie (`response.set_cookie`) respects the new parameters or behavior.

## Contracts & pitfalls
- The `require_device` dependency relies on `request.app.state.auth` being correctly initialized by the application setup; otherwise, it raises a 503 error.
- The `pair_finish` endpoint sets the session cookie using `DEVICE_TTL` and requires `request.url.scheme == "https"` for `secure=True` to be honored.
- The `logout` endpoint treats `LOCAL_BROWSER_ID` as a special case that cannot be revoked by the service.
- The `_ip(request)` function relies on `request.client` being present; if absent, it defaults to an empty string.

## Configuration
No configuration.
