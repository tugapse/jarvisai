# Device Pairing and Request Authentication (`ai/modules/server/services/auth.py`)

This file manages device pairing, authenticates incoming requests via tokens or local CLI credentials, enforces network trust, and handles rate limiting and security auditing for protected server routes.

## Look here to
- How to initiate a new device pairing sequence for a client.
- Where to find the configured list of trusted network CIDR ranges.
- How to check if a request is authenticated via a bearer token or an HttpOnly cookie.
- What the process is for a local CLI client to authenticate on the server machine.
- How to enforce rate limiting based on the requesting IP address.
- Where to find the logic for revoking a specific paired device.

## Not here
- The specific implementation details of the `TotpGuard` used for TOTP checks ([ai/modules/server/services/totp.md](/ai/modules/server/services/totp.md)).
- The definition of the `ProgramSetting` enum ([ai/config.md](/ai/config.md)).
- The logic for determining the user's directory structure ([ai/services/directory_manager.md](/ai/services/directory_manager.md)).

## How it works
### Starting Pairing
1. A request calls `AuthService.start_pairing` with a device name and IP.
2. `check_network` and `check_rate` are executed to validate the request context.
3. A unique `pairing_id` and a 6-digit `code` are generated.
4. The pairing is stored in `self.pairings` with a `PAIRING_TTL`.
5. `announce_code` prints the code to the server terminal, making it visible only to the server operator.
6. A dictionary containing the `pairing_id` is returned to the client.

### Finishing Pairing
1. The client calls `AuthService.finish_pairing` with the `pairing_id` and the code.
2. `check_network` and `check_rate` are executed.
3. The pairing is retrieved from `self.pairings` and checked for existence, expiration (`PAIRING_TTL`), and attempt count (`PAIRING_MAX_ATTEMPTS`).
4. The provided code is compared against the stored code using `hmac.compare_digest`.
5. If successful, the pairing is removed, a random token is generated, and a device record is created and saved via `DeviceStore.save()`.
6. The token and device dictionary are returned.

### Authenticating a Protected Request
1. `AuthService.authenticate` is called with IP, method, cookie, and authorization header.
2. `check_network` and `check_rate` are executed.
3. The token is extracted from the `authorization` header or the `cookie`.
4. If no token is found, an `AuthError(401)` is raised.
5. The code checks if the token matches the `local-cli` token if the request is not cookie-authenticated, calling `_local_device`.
6. If not local, `DeviceStore.by_token` searches for the device hash.
7. If found, the device expiration is checked.
8. If the request is cookie-authenticated and modifies state (not GET/HEAD/OPTIONS), `X-Jarvis-Client` header presence is verified (raises `AuthError(403)` if missing).
9. If the device hasn't been used in `RENEW_EVERY` seconds, its `last_used` and `expires_at` are updated and saved.
10. The device dictionary is returned.

### Local CLI Authentication
1. `AuthService.publish_local_token` writes a secret token to a file specified by `path` with mode 600.
2. `AuthService._local_device` validates an incoming token against `self.local_token` and verifies the IP address is loopback before returning the `local-cli` device structure.

## Changing it
### Adjusting Network Trust
1. Modify the `DEFAULT_TRUSTED_NETWORKS` list within `AuthService` or change how `ProgramSetting.SERVER_TRUSTED_NETWORKS` is loaded in `AuthService.__init__`.
2. If changing the default, ensure the `_networks` method correctly parses the new CIDR blocks.

### Changing Token Expiry Times
1. Modify the constants `PAIRING_TTL`, `DEVICE_TTL`, or `RENEW_EVERY` at the top of the file.
2. If changing `DEVICE_TTL`, ensure that the logic in `DeviceStore` and `AuthService.authenticate` correctly uses the new expiry logic.

### Modifying Rate Limiting Behavior
1. Change `FAILURES_PER_MINUTE` constant.
2. Adjust the time window check in `AuthService.check_rate` (currently 60 seconds).

## Contracts & pitfalls
- The `DeviceStore` relies on file permissions (mode 600) for `devices.json` to ensure only the server user can read paired devices.
- The local CLI token is written to a file with mode 600; failure to maintain this permission breaks local authentication.
- State-changing requests authenticated via cookie *must* include the `X-Jarvis-Client` header, or they will be rejected with `AuthError(403)`.
- The `DeviceStore` uses `threading.Lock` to ensure atomic read/write operations on the JSON file.
- The `check_rate` window is strictly 60 seconds.
- The `announce_code` function relies on `ai.functions.out` to print to the server terminal; this is the only way the pairing code is exposed.

## Configuration
- `ProgramSetting.SERVER_TRUSTED_NETWORKS`: Controls the list of IP ranges allowed to access protected routes. Default: `["127.0.0.0/8", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"]`.
- `FAILURES_PER_MINUTE`: Controls the maximum number of failed authentication attempts per IP before rate limiting kicks in. Default: 10.
