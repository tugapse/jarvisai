# Auth Service (`src/ai/modules/server/services/auth.py`)

This file manages device pairing, authenticates incoming requests based on tokens or local context, enforces network trust, and handles rate limiting for the server's protected routes.

## Look here to
- how to initiate a new device pairing request for a client
- what conditions allow a request from the local machine to authenticate as "local"
- how to check if a request is coming from a network listed in SERVER_TRUSTED_NETWORKS
- where to find the logic for token renewal and device expiry
- how to revoke a specific device by its ID
- what headers are required for a cross-site request to be considered valid

## Not here
- The definition of the specific network CIDR blocks: see `DEFAULT_TRUSTED_NETWORKS`.
- The implementation details of the TOTP guard: see [ai/modules/server/services/totp.md](/ai/modules/server/services/totp.md).
- The structure of the user directory paths: see [ai/services/directory_manager.md](/ai/services/directory_manager.md).
- The specific HTTP status codes returned by `AuthError`: see [ai/functions.md](/ai/functions.md).

## How it works
### Starting Device Pairing
1. Call `start_pairing(device_name, ip)` after verifying network trust and rate limits.
2. A random 6-digit code is generated and stored in `self.pairings` with a `PAIRING_TTL`.
3. `announce_code` prints the code to the server terminal.
4. The pairing ID and expiry are returned to the caller.

### Finishing Device Pairing
1. Call `finish_pairing(pairing_id, code, ip)` after verifying network trust and rate limits.
2. The system checks if the pairing exists, is not expired, and the provided code matches.
3. If successful, the pairing is removed, a new random token is generated, and a device record is created and saved via `self.store.save()`.
4. The token and device dictionary are returned.

### Authenticating a Protected Request
1. Call `authenticate(ip, method, cookie, authorization, client_header, local=False)`.
2. Network and rate checks are performed first.
3. The system attempts to extract a token from the `Authorization: Bearer` header or the `cookie`.
4. If no token is present and `local=True`, `_local` is called, which enforces `X-Jarvis-Client` header presence for non-safe methods.
5. If a token exists, it is checked against the cookie store or the local CLI token.
6. If found, the device is returned; if expired, it is checked against local fallback rules.
7. If the request is cookie-authenticated, it checks for `X-Jarvis-Client` if the method is not safe.
8. If the device is valid, its `last_used` and `expires_at` are renewed if necessary, and the device is returned.

### Local CLI Authentication
1. The CLI calls `publish_local_token(path)` to write a secret token to a file.
2. A request uses `_local_device(ip, token)` which verifies the token against `self.local_token` and ensures the IP is loopback.

### Local Browser Authentication
1. The system checks `is_local_request(ip, host, headers)` which requires `SERVER_TRUST_LOCALHOST` to be true, the IP to be loopback, the host to be loopback, and no proxy headers to be present.
2. If `local=True` in `authenticate`, `_local` is called, which enforces `X-Jarvis-Client` header presence for non-safe methods.

## Changing it
### Modifying Trusted Networks
1. Update the list of CIDR strings within `DEFAULT_TRUSTED_NETWORKS`.
2. If the change requires runtime configuration, ensure `ProgramSetting.SERVER_TRUSTED_NETWORKS` is correctly loaded via `ai.config.ProgramSetting`.

### Changing Pairing Timeouts
1. Adjust the constant `PAIRING_TTL` to change the validity window for pairing codes.
2. Adjust `PAIRING_MAX_ATTEMPTS` to change the maximum number of failed pairing attempts before invalidation.

### Altering Local Authentication Rules
1. Change the logic within `is_local_request` to modify the conditions for local authentication (e.g., changing which `PROXY_HEADERS` are checked).
2. If changing the default behavior, update the `SERVER_TRUST_LOCALHOST` setting default in `AuthService.__init__`.

## Contracts & pitfalls
- Device pairing is a one-time setup; subsequent authentication relies on the issued token.
- The `DeviceStore` relies on file permissions (`0o600`) for security; failure to maintain this risks data exposure.
- Rate limiting (`FAILURES_PER_MINUTE`) is applied per IP address and is managed under `self._lock`.
- Cookie-authenticated requests that change state (non-safe methods) *must* carry the `X-Jarvis-Client` header to prevent CSRF.
- The local browser authentication (`is_local_request`) is highly dependent on the absence of proxy headers to prevent reverse proxy spoofing.
- The local CLI token is written to a file with mode `0o600` and must be read only by the owning user.

## Configuration
SERVER_TRUST_LOCALHOST: Controls whether requests from loopback addresses authenticate as the device "local" by default. Default: True.
SERVER_TRUSTED_NETWORKS: A list of CIDR strings defining networks allowed to access protected routes. Default: ["127.0.0.0/8", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"].
FAILURES_PER_MINUTE: The maximum number of failed authentication attempts allowed per IP within 60 seconds. Default: 10.
