"""Time-based one-time codes (RFC 6238, the format authenticator apps use) for approving the most
dangerous agent tools. Pure standard library: HMAC-SHA1, 30-second steps, 6 digits.

The secret lives in a file only the server user can read and is created from the server's own
terminal (``ai server totp-setup``), so a web client can never read or replace it.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import threading
import time
from typing import Optional
from urllib.parse import quote

STEP = 30
DIGITS = 6
WINDOW = 1  # accept the previous and next step too (clock drift)


def generate_secret() -> str:
    """
    Generates a random 160-bit secret suitable for TOTP applications.

    Returns:
        str: The secret encoded in base32 format, ready for authenticator apps.
    """
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret: str, counter: int) -> str:
    """
    Calculates the TOTP code for a given secret and time counter.

    Args:
        secret: The base32 encoded secret key.
        counter: The time step counter (T in RFC 6238).

    Returns:
        str: The 6-digit code as a zero-padded string.
    """
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** DIGITS).zfill(DIGITS)


def provisioning_uri(secret: str, account: str = "server", issuer: str = "Jarvis") -> str:
    """
    Generates the otpauth:// URI required for importing the secret into an authenticator app.

    Args:
        secret: The secret key string.
        account: The user or entity account name. Defaults to "server".
        issuer: The name of the service provider. Defaults to "Jarvis".

    Returns:
        str: The complete otpauth:// URI string.
    """
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}"
            f"&issuer={quote(issuer)}&digits={DIGITS}&period={STEP}")


class TotpGuard:
    """
    Manages the TOTP secret and verifies incoming codes against the stored secret.

    This class handles reading the secret from a file, generating a new one, and
    checking if a provided code matches the expected code within the allowed time window.
    """

    def __init__(self, path: str, clock=time.time):
        """
        Initializes the TotpGuard.

        Args:
            path: The file path where the secret JSON is stored.
            clock: A callable function representing the current time (defaults to time.time).
        """
        self.path = path
        self.clock = clock
        self._lock = threading.Lock()
        self._last_counter = -1

    @property
    def enabled(self) -> bool:
        """
        Checks if a secret is currently loaded and available for verification.

        Returns:
            bool: True if a secret is present in the configuration file, False otherwise.
        """
        return self._secret() is not None

    def _secret(self) -> Optional[str]:
        """
        Reads and returns the secret from the configured file path.

        Returns:
            Optional[str]: The secret string if read successfully, None otherwise.
        """
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f).get("secret") or None
        except (FileNotFoundError, ValueError, OSError):
            return None

    def setup(self) -> str:
        """
        Generates a new secret, saves it to the configured path, and returns it.

        WARNING: Calling this method will overwrite any existing secret, invalidating
        all current authenticator app entries.

        Returns:
            str: The newly generated secret key.
        """
        secret = generate_secret()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"secret": secret, "created": int(self.clock())}, f)
        os.chmod(self.path, 0o600)
        return secret

    def verify(self, code: Optional[str]) -> bool:
        """
        Verifies if the provided code matches the expected TOTP code within the allowed window.

        Args:
            code: The code provided by the user (e.g., from an authenticator app).

        Returns:
            bool: True if the code is valid and has not been used in this time window, False otherwise.
        """
        secret = self._secret()
        code = (code or "").replace(" ", "")
        if secret is None or len(code) != DIGITS or not code.isdigit():
            return False
        now = int(self.clock()) // STEP
        with self._lock:
            for counter in range(now - WINDOW, now + WINDOW + 1):
                if counter > self._last_counter and hmac.compare_digest(code_at(secret, counter), code):
                    self._last_counter = counter
                    return True
        return False