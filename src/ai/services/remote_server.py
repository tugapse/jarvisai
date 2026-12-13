"""The CLI talking to a JARVIS server on another machine (e.g. ``ai knowledge sync server-x:9999``).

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
    """
    Translates a localization key into a display string.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to format the string (e.g., for placeholders).
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"services.remote_server.{key}", **kwargs)


class RemoteServerError(Exception):
    """
    Exception raised when a request to the remote server is refused or cannot be answered.

    The message contained within this exception is intended to be displayed to the user.
    """


def normalize_url(address: str) -> str:
    """
    Normalizes a server address string into a standard HTTP URL format.

    This function handles various input formats like ``server-x:9999``, ``server-x``, or ``http://server-x:9999/``,
    ensuring the output is always in the form ``http://host:port``.

    :param address: The raw address string provided by the user.
    :raises RemoteServerError: If no address is provided.
    :return: The normalized URL string.
    """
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
    """
    Determines the default file path where remote server authentication tokens are stored.

    The path is located within the user's directory structure:
    <user_directory>/server/remote_tokens.json.

    :return: The full path to the token storage file.
    """
    from ai.services.directory_manager import DirectoryManager
    return os.path.join(DirectoryManager().get_user_directory(), "server", "remote_tokens.json")


class TokenStore:
    """
    Manages the storage and retrieval of authentication tokens for various remote servers.

    Tokens are keyed by the server's URL and are stored in a file accessible only by the current user.
    """

    def __init__(self, path: Optional[str] = None):
        """
        Initializes the TokenStore.

        :param path: Optional path to the token file. If None, the default path is used.
        """
        self.path = path or default_token_path()

    def _load(self) -> Dict[str, str]:
        """
        Loads the token dictionary from the configured file path.

        Handles FileNotFoundError or JSON decoding errors by returning an empty dictionary.

        :return: A dictionary mapping URLs to tokens.
        """
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}

    def get(self, url: str) -> Optional[str]:
        """
        Retrieves the stored token for a specific server URL.

        :param url: The URL of the remote server.
        :return: The stored token string, or None if not found.
        """
        return self._load().get(url)

    def set(self, url: str, token: Optional[str]) -> None:
        """
        Sets or removes a token for a specific server URL and persists the change to disk.

        If token is None, the entry for the URL is deleted. The file is written securely
        with mode 600 permissions.

        :param url: The URL of the remote server.
        :param token: The token string to store, or None to remove the token.
        :raises OSError: If file system operations fail during writing.
        """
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
    """
    Represents a connection to a single remote server.

    This class handles URL normalization, token management, and executing HTTP requests.
    It automatically attempts to pair with the server if no valid token is present.
    """

    def __init__(self, address: str, tokens: Optional[TokenStore] = None, ask: Callable[[str], str] = input,
                 request: Optional[Callable[..., Any]] = None, device_name: Optional[str] = None):
        """
        Initializes the RemoteServer instance.

        :param address: The address string of the remote server (e.g., 'server-x:9999').
        :param tokens: An optional TokenStore instance to use for token persistence.
        :param ask: A callable function used to prompt the user for input (e.g., during pairing). Defaults to input().
        :param request: An optional HTTP request function (e.g., httpx.request). Defaults to httpx.request.
        :param device_name: A descriptive name for this CLI instance when interacting with the server.
        """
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
        """
        Sends an HTTP request to the remote server with specified headers and token.

        :param method: The HTTP method (e.g., "GET", "POST").
        :param path: The API path relative to the server URL.
        :param token: The authentication token to include in the Authorization header.
        :param timeout: The request timeout in seconds.
        :param kwargs: Additional keyword arguments passed to the underlying request function.
        :raises RemoteServerError: If the server fails to answer or returns an error status.
        :return: The response object from the HTTP request.
        """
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
        """
        Extracts a detailed message from an HTTP response object.

        It attempts to parse a 'detail' field from JSON, falls back to the response text,
        and finally defaults to the HTTP status code.

        :param response: The response object received from the server.
        :return: A string containing the error detail or status code.
        """
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = None
        return str(detail or getattr(response, "text", "") or f"HTTP {response.status_code}")

    def call(self, method: str, path: str, timeout: float = 120.0, **kwargs) -> Any:
        """
        Executes a protected request against the remote server.

        If a token exists, it is used. If the server returns a 401 Unauthorized,
        the existing token is invalidated, and the pairing process is automatically initiated
        to obtain a fresh token. If the request fails with any other 4xx/5xx status,
        a RemoteServerError is raised.

        :param method: The HTTP method to use.
        :param path: The API path.
        :param timeout: The request timeout.
        :param kwargs: Additional keyword arguments for the request.
        :return: The JSON response body parsed as a Python object.
        :raises RemoteServerError: If the request fails due to server refusal or authentication issues.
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
        """
        Initiates and completes the pairing process with the remote server.

        This method first starts the pairing sequence, prompts the user for the 6-digit code,
        and then attempts to finish the pairing. It retries up to 5 times if the code is incorrect.

        :return: The newly obtained authentication token string.
        :raises RemoteServerError: If pairing is refused by the server, input is unavailable,
                                   or the maximum number of pairing attempts is reached.
        """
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