"""
Device pairing and request authentication for the server's protected routes.

A device pairs once: it asks for a pairing, the server prints a 6-digit code in its own
terminal, and the device sends the code back. The server then issues a random token for that
device, stores only its SHA-256 hash, and sets it as an HttpOnly cookie (browsers) or returns
it once (CLI clients that send ``Authorization: Bearer``).

Every protected request must also come from a trusted network, and a cookie-authenticated
request that changes state must carry ``X-Jarvis-Client`` (a header a cross-site form cannot
send). Failed attempts are rate limited per IP, and every security event is audited.

The CLI on the server's own machine does not pair: the server writes a random local token to a
file only its user can read (``<pid>.token`` next to its process registry entry), and accepts it
from loopback addresses as the device ``local-cli``. Reading that file proves the caller is the
same user on the same machine.

A browser on the server's own machine does not pair either (``SERVER_TRUST_LOCALHOST``, on by
default): a request from a loopback address, addressed to a loopback host name and carrying no
proxy headers authenticates as the device ``local``. The host check stops DNS rebinding (a remote
page whose name resolves to 127.0.0.1 still sends its own name), the proxy check stops a reverse
proxy on this machine from passing remote requests off as local, and changes still need
``X-Jarvis-Client`` (a header a cross-site page cannot send without CORS approval).
"""

import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Dict, List, Optional

import ai.functions as func
from ai.config import ProgramSetting
from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.auth.{key}", **kwargs)


COOKIE_NAME = "jarvis_session"
# Random id per browser (not a secret, not a login): an unpaired browser only sees its own chat
# sessions. Stored hashed in the session files ("owner").
CLIENT_ID_COOKIE = "jarvis_client"
CLIENT_ID_TTL = 365 * 24 * 3600
CLIENT_HEADER = "x-jarvis-client"
PAIRING_TTL = 120
PAIRING_MAX_ATTEMPTS = 5
DEVICE_TTL = 30 * 24 * 3600
LOCAL_DEVICE_ID = "local-cli"   # the device a request with the local token authenticates as
LOCAL_BROWSER_ID = "local"      # the device a browser on this machine authenticates as
LOOPBACK_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}
PROXY_HEADERS = ("x-forwarded-for", "forwarded", "x-real-ip", "x-forwarded-host")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
RENEW_EVERY = 3600              # sliding expiry is written at most once an hour per device
FAILURES_PER_MINUTE = 10
DEFAULT_TRUSTED_NETWORKS = [
    "127.0.0.0/8", "::1/128",                          # this machine
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",   # private LAN
    "100.64.0.0/10",                                   # Tailscale / CGNAT
]


class AuthError(Exception):
    """A refused request; ``status`` is the HTTP code (401, 403, 404, 410, 429)."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class DeviceStore:
    """Paired devices in a JSON file only the server user can read (mode 600)."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self.devices: Dict[str, dict] = self._load()

    def _load(self) -> Dict[str, dict]:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception as e:
            func.error(_t("error.unreadable_device_file", path=self.path, e=e))
            return {}

    def save(self) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = f"{self.path}.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.devices, f, indent=2)
            os.replace(tmp, self.path)

    def by_token(self, token: str) -> Optional[dict]:
        wanted = _hash(token)
        for device in self.devices.values():
            if hmac.compare_digest(device.get("token_hash", ""), wanted):
                return device
        return None


class AuthService:
    """Pairing, token checks, network and rate limits, audit log."""

    def __init__(self, config=None, devices_path: Optional[str] = None, audit_path: Optional[str] = None,
                 clock=time.time, totp_path: Optional[str] = None):
        self.config = config
        self.clock = clock
        directory = DirectoryManager()
        self.store = DeviceStore(devices_path or os.path.join(directory.get_user_directory(), "server", "devices.json"))
        from ai.modules.server.services.totp import TotpGuard
        self.totp = TotpGuard(totp_path or os.path.join(os.path.dirname(self.store.path), "totp.json"), clock=clock)
        self.audit_path = audit_path or os.path.join(directory.get_system_logs_directory(), "server_audit.log")
        self.pairings: Dict[str, dict] = {}
        self._failures: Dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()
        self.networks = self._networks()
        self.local_token = secrets.token_urlsafe(32)
        self.trust_localhost = self._flag(ProgramSetting.SERVER_TRUST_LOCALHOST, True)

    # --- settings --------------------------------------------------------------------

    def _setting(self, key: ProgramSetting, default):
        try:
            value = self.config.get(key) if self.config is not None else None
        except Exception:
            value = None
        return default if value in (None, "", []) else value

    def _flag(self, key: ProgramSetting, default: bool) -> bool:
        value = self._setting(key, default)
        if isinstance(value, str):
            return value.strip().lower() not in ("0", "false", "no", "off")
        return bool(value)

    def _networks(self) -> List[ipaddress._BaseNetwork]:
        nets = []
        for cidr in self._setting(ProgramSetting.SERVER_TRUSTED_NETWORKS, DEFAULT_TRUSTED_NETWORKS):
            try:
                nets.append(ipaddress.ip_network(cidr, strict=False))
            except ValueError:
                func.error(_t("warn.invalid_network", cidr=cidr))
        return nets

    # --- checks ----------------------------------------------------------------------

    def check_network(self, ip: Optional[str]) -> None:
        try:
            address = ipaddress.ip_address(ip or "")
        except ValueError:
            raise AuthError(403, _t("error.unknown_address"))
        if not any(address in net for net in self.networks):
            self.audit("denied_network", ip=ip)
            raise AuthError(403, _t("error.untrusted_network"))

    def check_rate(self, ip: str) -> None:
        with self._lock:
            window = self._failures[ip]
            now = self.clock()
            while window and window[0] < now - 60:
                window.popleft()
            if len(window) >= FAILURES_PER_MINUTE:
                raise AuthError(429, _t("error.rate_limited"))

    def fail(self, ip: str, status: int, detail: str, **audit) -> AuthError:
        with self._lock:
            self._failures[ip].append(self.clock())
        self.audit("auth_failed", ip=ip, reason=detail, **audit)
        return AuthError(status, detail)

    # --- pairing ---------------------------------------------------------------------

    def start_pairing(self, device_name: str, ip: str) -> dict:
        self.check_network(ip)
        self.check_rate(ip)
        name = (device_name or "").strip()[:64] or "device"
        pairing_id = uuid.uuid4().hex
        code = f"{secrets.randbelow(10 ** 6):06d}"
        now = self.clock()
        with self._lock:
            self.pairings = {k: v for k, v in self.pairings.items() if v["expires"] > now}
            self.pairings[pairing_id] = {"code": code, "name": name, "expires": now + PAIRING_TTL,
                                         "attempts": 0, "ip": ip}
        self.audit("pair_start", ip=ip, name=name)
        self.announce_code(name, ip, code)
        return {"pairing_id": pairing_id, "expires_in": PAIRING_TTL}

    @staticmethod
    def announce_code(name: str, ip: str, code: str) -> None:
        """Shows the code on the server's terminal only: whoever reads it there is trusted."""
        func.out(_t("status.pairing_request_code", name=name, ip=ip, code=code[:3], code1=code[3:], PAIRING_TTL=PAIRING_TTL // 60),
                 level="WARNING")

    def finish_pairing(self, pairing_id: str, code: str, ip: str) -> tuple:
        """Returns (token, device). Raises 401 wrong code, 404 unknown, 410 expired or void."""
        self.check_network(ip)
        self.check_rate(ip)
        with self._lock:
            pairing = self.pairings.get(pairing_id)
        if pairing is None:
            raise self.fail(ip, 404, _t("error.unknown_pairing"))
        if pairing["expires"] <= self.clock() or pairing["attempts"] >= PAIRING_MAX_ATTEMPTS:
            self.pairings.pop(pairing_id, None)
            raise self.fail(ip, 410, _t("error.pairing_expired"))
        if not hmac.compare_digest(pairing["code"], str(code or "").replace(" ", "")):
            pairing["attempts"] += 1
            if pairing["attempts"] >= PAIRING_MAX_ATTEMPTS:
                self.pairings.pop(pairing_id, None)
            raise self.fail(ip, 401, _t("error.wrong_code"), name=pairing["name"])
        self.pairings.pop(pairing_id, None)

        token = secrets.token_urlsafe(32)
        now = self.clock()
        device = {"device_id": uuid.uuid4().hex[:12], "name": pairing["name"], "token_hash": _hash(token),
                  "created": now, "last_used": now, "expires_at": now + DEVICE_TTL, "ip": ip}
        self.store.devices[device["device_id"]] = device
        self.store.save()
        self.audit("pair_ok", ip=ip, device_id=device["device_id"], name=device["name"])
        return token, device

    # --- local CLI -------------------------------------------------------------------

    def publish_local_token(self, path: str) -> None:
        """Writes the local token to ``path`` (mode 600) for this machine's CLI to read."""
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(self.local_token)

    def _local_device(self, ip: str, token: str) -> Optional[dict]:
        """The ``local-cli`` device when ``token`` is the local token sent from this machine."""
        if not token or not hmac.compare_digest(token, self.local_token):
            return None
        try:
            if not ipaddress.ip_address(ip).is_loopback:
                return None
        except ValueError:
            return None
        now = self.clock()
        return {"device_id": LOCAL_DEVICE_ID, "name": _t("label.local_cli"), "created": now, "last_used": now,
                "expires_at": now + DEVICE_TTL, "ip": ip}

    # --- browsers on this machine ----------------------------------------------------

    def is_local_request(self, ip: Optional[str], host: Optional[str], headers=None) -> bool:
        """
        True for a request from this machine to a loopback host name, not relayed by a proxy.
        ``headers`` is any mapping with lowercase-insensitive ``get`` (Starlette headers, a dict).
        """
        if not self.trust_localhost:
            return False
        try:
            if not ipaddress.ip_address(ip or "").is_loopback:
                return False
        except ValueError:
            return False
        if not _is_loopback_host(host):
            return False
        return not any((headers or {}).get(name) for name in PROXY_HEADERS)

    def _local_browser(self, ip: str) -> dict:
        now = self.clock()
        return {"device_id": LOCAL_BROWSER_ID, "name": _t("label.this_machine"), "local": True, "created": now,
                "last_used": now, "expires_at": None, "ip": ip}

    # --- requests --------------------------------------------------------------------

    def authenticate(self, ip: str, method: str, cookie: Optional[str], authorization: Optional[str],
                     client_header: Optional[str], local: bool = False) -> dict:
        """
        The device a protected request comes from. Raises AuthError otherwise. ``local`` is
        ``is_local_request`` for this request: without a valid token it is the device ``local``.
        """
        self.check_network(ip)
        self.check_rate(ip)
        bearer = (authorization or "")
        token = bearer[len((_t("label.bearer_prefix") + " ")):].strip() if bearer.startswith((_t("label.bearer_prefix") + " ")) else ""
        from_cookie = not token and bool(cookie)
        token = token or (cookie or "")
        safe = method.upper() in SAFE_METHODS
        if not token:
            if local:
                return self._local(ip, safe, client_header)
            raise AuthError(401, _t("error.not_paired"))
        found = None if from_cookie else self._local_device(ip, token)
        if found is not None:
            return found
        device = self.store.by_token(token)
        now = self.clock()
        if device is None or device["expires_at"] <= now:
            if local:   # a stale cookie must not lock this machine out
                return self._local(ip, safe, client_header)
            if device is None:
                raise self.fail(ip, 401, _t("error.unknown_or_revoked_device"))
            raise self.fail(ip, 401, _t("error.pairing_expired_device"), device_id=device["device_id"])
        if from_cookie and not safe and not client_header:
            # A cross-site form can send the cookie but not a custom header.
            raise self.fail(ip, 403, _t("error.missing_client_header"), device_id=device["device_id"])
        if now - device.get("last_used", 0) > RENEW_EVERY:
            device["last_used"], device["expires_at"] = now, now + DEVICE_TTL
            self.store.save()
        return device

    def _local(self, ip: str, safe: bool, client_header: Optional[str]) -> dict:
        if not safe and not client_header:
            # Any page open in this machine's browser could send a simple cross-site form.
            raise self.fail(ip, 403, _t("error.missing_client_header"), device_id=LOCAL_BROWSER_ID)
        return self._local_browser(ip)

    def peek_device(self, cookie: Optional[str], authorization: Optional[str],
                    local: bool = False) -> Optional[dict]:
        """
        The paired device behind a request, or None — without rate limits, audit or renewal.
        Used to decide what an open route shows (e.g. all chat sessions vs. this browser's own).
        ``local`` (see ``is_local_request``) counts as the device ``local`` when no token is valid.
        """
        bearer = authorization or ""
        token = bearer[len((_t("label.bearer_prefix") + " ")):].strip() if bearer.startswith((_t("label.bearer_prefix") + " ")) else (cookie or "")
        device = self.store.by_token(token) if token else None
        if device is not None and device["expires_at"] > self.clock():
            return device
        return self._local_browser("") if local else None

    def list_devices(self, current_id: Optional[str] = None) -> List[dict]:
        return [{"device_id": d["device_id"], "name": d["name"], "created": d["created"],
                 "last_used": d["last_used"], "expires_at": d["expires_at"],
                 "current": d["device_id"] == current_id}
                for d in sorted(self.store.devices.values(), key=lambda d: d["created"])]

    def revoke(self, device_id: str, by: Optional[str] = None, ip: Optional[str] = None) -> None:
        if self.store.devices.pop(device_id, None) is None:
            raise AuthError(404, _t("error.device_not_found", device_id=device_id))
        self.store.save()
        self.audit("revoke", ip=ip, device_id=device_id, by=by)

    # --- audit -----------------------------------------------------------------------

    def audit(self, event: str, **data) -> None:
        """One JSON line per security event (pairing, failures, revokes, agent actions)."""
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
                  **{k: v for k, v in data.items() if v is not None}}
        try:
            os.makedirs(os.path.dirname(self.audit_path), exist_ok=True)
            with open(self.audit_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as e:
            func.error(_t("error.audit_write_failed", e=e))


def _is_loopback_host(host: Optional[str]) -> bool:
    """True for a Host header naming this machine: localhost or a loopback address, any port."""
    host = (host or "").strip().lower()
    if not host:
        return False
    if host.startswith("["):                       # [::1]:9999
        name = host[1:host.find("]")] if "]" in host else ""
    elif host.count(":") == 1:                     # localhost:9999, 127.0.0.1:9999
        name = host.rsplit(":", 1)[0]
    else:                                          # localhost, 127.0.0.1, ::1
        name = host
    name = name.rstrip(".")
    if name in LOOPBACK_HOSTS or name.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def owner_key(client_id: Optional[str]) -> Optional[str]:
    """What a session file stores for the browser that created it (a hash of its client id)."""
    return hashlib.sha256(client_id.encode()).hexdigest()[:32] if client_id else None
