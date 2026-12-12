"""
The CLI talking to a JARVIS server on another machine (e.g. ``ai knowledge sync server-x:9999``).

Protected routes need a paired device. The first time, the CLI pairs like a browser does: the
server prints a 6-digit code in its terminal (or its service log), the user types it here, and
the token the server returns is kept in ``<root>/user/server/remote_tokens.json`` (mode 600),
one per server URL. A refused token (revoked, expired) is dropped and pairing starts again.
"""

import json
import os
import socket
from typing import Any, Callable, Dict, Optional

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"services.remote_server.{key}", **kwargs)


class RemoteServerError(Exception):
    """A request the server refused or could not answer; the message is meant for the user."""


def normalize_url(address: str) -> str:
    """``server-x:9999`` / ``server-x`` / ``http://server-x:9999/`` → ``http://server-x:9999``."""
    address = (address or "").strip().rstrip("/")
    if not address:
        raise RemoteServerError(_t("error.no_server_given"))
    if "://" not in address:
        address = f"http://{address}"
    scheme, _, rest = address.partition("://")
    host = rest.split("/", 1)[0]
    if ":" not in host.rsplit("]", 1)[-1]:
        host = f"{host}:9999"
    return f"{scheme}://{host}"


def default_token_path() -> str:
    from ai.services.directory_manager import DirectoryManager
    return os.path.join(DirectoryManager().get_user_directory(), "server", "remote_tokens.json")


class TokenStore:
    """Tokens for other servers, keyed by URL, in a file only this user can read."""

    def __init__(self, path: Optional[str] = None):
        self.path = path or default_token_path()

    def _load(self) -> Dict[str, str]:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}

    def get(self, url: str) -> Optional[str]:
        return self._load().get(url)

    def set(self, url: str, token: Optional[str]) -> None:
        data = self._load()
        if token:
            data[url] = token
        else:
            data.pop(url, None)
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        tmp = f"{self.path}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)


class RemoteServer:
    """One remote server: requests with this machine's token, pairing when there is none."""

    def __init__(self, address: str, tokens: Optional[TokenStore] = None, ask: Callable[[str], str] = input,
                 request: Optional[Callable[..., Any]] = None, device_name: Optional[str] = None):
        self.url = normalize_url(address)
        self.tokens = tokens or TokenStore()
        self.ask = ask
        if request is None:
            import httpx
            request = httpx.request
        self._request = request
        self.device_name = device_name or f"{socket.gethostname()} CLI"

    # --- requests ----------------------------------------------------------------------

    def _send(self, method: str, path: str, token: Optional[str], timeout: float, **kwargs):
        from ai.services.locale_service import language_headers
        headers = {"X-Jarvis-Client": "cli", **language_headers()}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            return self._request(method, f"{self.url}{path}", headers=headers, timeout=timeout, **kwargs)
        except Exception as e:
            raise RemoteServerError(_t("error.server_not_answering", url=self.url, e=e)) from e

    @staticmethod
    def _detail(response) -> str:
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = None
        return str(detail or getattr(response, "text", "") or f"HTTP {response.status_code}")

    def call(self, method: str, path: str, timeout: float = 120.0, **kwargs) -> Any:
        """
        A protected request with this machine's token. Without one it is tried as is (a server on
        this machine trusts it), then pairs on 401; a refused token is dropped and pairing redone.
        """
        token = self.tokens.get(self.url)
        response = self._send(method, path, token, timeout, **kwargs)
        if response.status_code == 401:
            if token:
                self.tokens.set(self.url, None)
                func.out(_t("warn.token_expired", url=self.url, response=self._detail(response)),
                         level="WARNING")
            response = self._send(method, path, self.pair(), timeout, **kwargs)
        if response.status_code >= 400:
            raise RemoteServerError(f"{self.url}: {self._detail(response)}")
        return response.json()

    # --- pairing -----------------------------------------------------------------------

    def pair(self) -> str:
        """Pairs this machine with the server; returns (and keeps) the token."""
        started = self._send("POST", "/api/v1/auth/pair/start", None, 30.0, json={"device_name": self.device_name})
        if started.status_code >= 400:
            raise RemoteServerError(_t("error.pairing_refused", url=self.url, started=self._detail(started)))
        pairing_id = started.json()["pairing_id"]
        func.out(_t("status.pairing_started", device_name=self.device_name, url=self.url))
        for _ in range(5):
            try:
                code = self.ask((_t("question.code_prompt") + " ")).strip().replace(" ", "")
            except EOFError:
                raise RemoteServerError(_t("error.pairing_requires_input"))
            finished = self._send("POST", "/api/v1/auth/pair/finish", None, 30.0,
                                  json={"pairing_id": pairing_id, "code": code, "return_token": True})
            if finished.status_code == 200:
                token = finished.json()["token"]
                self.tokens.set(self.url, token)
                func.out(_t("status.pairing_successful", url=self.url), level="INFO")
                return token
            if finished.status_code != 401:
                raise RemoteServerError(_t("error.pairing_failed", url=self.url, finished=self._detail(finished)))
            func.out(_t("warn.wrong_code"), level="WARNING")
        raise RemoteServerError(_t("error.pairing_failed_max_attempts"))
