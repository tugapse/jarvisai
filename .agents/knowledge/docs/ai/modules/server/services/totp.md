# TotpGuard (`ai/modules/server/services/totp.py`)

This file implements Time-based One-Time Password (TOTP) generation and verification, securing access to dangerous agent tools using RFC 6238 standards.

## Look here to
- How to generate a new TOTP secret for a server instance.
- Where to find the `otpauth://` URI for setting up authenticator apps.
- How to verify a user-provided TOTP code against the stored secret.
- What the acceptable clock drift window (`WINDOW`) is for code acceptance.

## Not here
- The definition of the agent tools being protected (implied by usage context).
- The logic for reading the secret file path (handled by the `TotpGuard` instance).

## How it works
### Generating a Secret
1. Call `generate_secret()` to create a random 160-bit secret encoded in base32.

### Provisioning URI Generation
1. Call `provisioning_uri(secret, account, issuer)` to construct the standard `otpauth://` URI string using the provided secret.

### Setting up the Guard
1. Instantiate `TotpGuard` with the path to the secret file.
2. Call `guard.setup()` to generate a new secret, write it to the file (with permissions 0o600), and return the secret string.

### Verifying a Code
1. Call `guard.verify(code)`:
    a. Retrieve the secret using `guard._secret()`.
    b. Calculate the current time step (`now = int(self.clock()) // STEP`).
    c. Acquire the internal lock (`self._lock`).
    d. Iterate through counters from `now - WINDOW` to `now + WINDOW`.
    e. For each counter, check if it is greater than `self._last_counter` AND if `code_at(secret, counter)` matches the input `code` using `hmac.compare_digest`.
    f. If a match is found and it's a new counter, update `self._last_counter` and return `True`.
    g. If no match is found after checking the window, return `False`.

## Changing it
### Adjusting TOTP Time Step or Digits
1. Modify the global constants `STEP` (default 30) or `DIGITS` (default 6) at the top of the file.
2. If changing `DIGITS`, ensure any consuming code relying on the length check in `TotpGuard.verify` is updated or that the change is documented.

### Changing Secret File Permissions
1. Modify the octal mode used in `os.open` within `TotpGuard.setup()` (currently `0o600`).
2. Ensure the calling process has the necessary permissions to write and set the mode on the target path.

## Contracts & pitfalls
- The secret must be created using `TotpGuard.setup()` to ensure it is written with restrictive permissions (`0o600`).
- The `TotpGuard` relies on the file at `self.path` containing a valid JSON structure with a "secret" key. Failure to load this results in `enabled` being `False`.
- The `verify` method enforces non-replayability by tracking `self._last_counter`; if a code is accepted, the counter advances, preventing immediate reuse.
- The time window (`WINDOW`) dictates how far back/forward the system accepts codes due to clock drift.
- The secret is expected to be base32 encoded and must be correctly padded/decoded by `code_at`.

## Configuration
No configuration.
