# TotpGuard (`src/ai/modules/server/services/totp.py`)

This file implements Time-based One-Time Password (TOTP) generation and verification, specifically for securing dangerous agent tools using RFC 6238 standards.

## Look here to
- How to generate a new TOTP secret for server setup.
- Where to find the `otpauth://` URI format for authenticator apps.
- How to check if a provided code matches the current or adjacent time windows.
- What the `TotpGuard` class requires to be initialized (file path).

## Not here
- The core logic for agent tool execution or routing.
- The definition of the agent payload structure.
- The mechanism for loading secrets from external configuration files (secrets are loaded from a specific file path provided to `TotpGuard`).

## How it works
### Generating a Secret
1. `generate_secret()` creates a random 160-bit secret and returns it encoded in base32.

### Provisioning URI Generation
1. `provisioning_uri()` takes a secret and optional account/issuer names to construct the standard `otpauth://` URI string.

### TOTP Code Calculation
1. `code_at(secret, counter)` decodes the base32 secret, calculates the HMAC-SHA1 digest using the provided counter, extracts the dynamic offset, and returns the resulting 6-digit code.

### Code Verification Flow
1. `TotpGuard.verify(code)` first retrieves the secret via `_secret()`.
2. It calculates the current time step (`now = int(self.clock()) // STEP`).
3. It acquires the `_lock` to ensure atomic checking.
4. It iterates through counters from `now - WINDOW` to `now + WINDOW` (inclusive).
5. For each counter, it checks if the counter is greater than `self._last_counter` AND if `code_at(secret, counter)` matches the input `code` using `hmac.compare_digest`.
6. If a match is found and the counter is newer, `self._last_counter` is updated, and `True` is returned.
7. If the loop completes without a match, `False` is returned.

## Changing it
### Adjusting Time Window Tolerance
1. Modify the `WINDOW` constant at the top of the file to accept more or fewer time steps for clock drift.
2. If changing `WINDOW`, ensure any calling code relying on the current drift tolerance is updated.

### Changing Code Length
1. Modify the `DIGITS` constant to change the required length of the TOTP code.
2. Update the validation logic within `TotpGuard.verify` to match the new length.

## Contracts & pitfalls
- The secret must be stored in a file readable only by the server user (permissions set to `0o600` during `setup`).
- `TotpGuard.verify` relies on `self.clock()` returning a consistent time source; if the clock source changes unexpectedly, verification may fail.
- The `_last_counter` prevents replay attacks; if this state is lost or reset unexpectedly, the system might accept old codes again.
- The secret loaded via `_secret()` must be valid JSON containing a "secret" key, or the guard will be disabled (`enabled` will be `False`).

## Configuration
No configuration.
