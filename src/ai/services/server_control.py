"""
Load and unload models on a JARVIS server running on this machine (``ai models load|unload|status``).

The server is found in the process registry (like ``LocalServerFinder``). Loading and unloading
are protected routes: the CLI sends the server's local token (``<pid>.token`` next to its registry
entry, readable only by the same user), so it needs no pairing.
"""

from typing import Callable, List, Optional

from ai.services.local_server import LocalServerFinder, read_local_token
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"services.server_control.{key}", **kwargs)


ON_BUSY = ("wait", "fail", "force")


class ServerControlError(Exception):
    """A request the server refused or could not answer; the message is meant for the user."""


def _port(endpoint: str) -> str:
    return endpoint.rstrip("/").rsplit(":", 1)[-1]


def pick_server(servers: List[dict], target: Optional[str] = None) -> dict:
    """
    The server to talk to: the one matching ``target`` (a port or an endpoint URL), or the only
    one running.

    Raises:
        ServerControlError: None is running, none matches, or several do and none was named.
    """
    if not servers:
        raise ServerControlError(_t("error.no_server_running"))
    if target:
        wanted = str(target).strip().rstrip("/")
        found = [s for s in servers
                 if s["endpoint"].rstrip("/") == wanted or _port(s["endpoint"]) == wanted]
        if not found:
            raise ServerControlError(_t("error.no_server_at_target", target=target, s=", ".join(s["endpoint"] for s in servers)))
        return found[0]
    if len(servers) > 1:
        raise ServerControlError(_t("error.multiple_servers_running", s=", ".join(s["endpoint"] for s in servers)))
    return servers[0]


class ServerControl:
    """Talks to one local server: what it has loaded, load a config, unload."""

    def __init__(self, server: dict, token: Optional[str] = None,
                 request: Optional[Callable[..., object]] = None):
        """
        Args:
            server: Registry entry (``endpoint``, ``pid``, ``activity``).
            token: Its local token (default: read from the registry folder).
            request: ``request(method, url, headers=..., json=..., timeout=...)`` returning an
                     httpx-like response (default ``httpx.request``); for tests.
        """
        self.server = server
        self.endpoint = server["endpoint"].rstrip("/")
        self.token = token if token is not None else read_local_token(server)
        if request is None:
            import httpx
            request = httpx.request
        self._request = request

    @classmethod
    def find(cls, target: Optional[str] = None, finder: Optional[LocalServerFinder] = None) -> "ServerControl":
        return cls(pick_server((finder or LocalServerFinder()).servers(), target))

    def _call(self, method: str, path: str, body: Optional[dict] = None, timeout: Optional[float] = 10.0,
              protected: bool = False):
        from ai.services.locale_service import language_headers
        headers = {"X-Jarvis-Client": "cli", **language_headers()}
        if protected:
            if not self.token:
                raise ServerControlError(
                    _t("error.no_local_token", endpoint=self.endpoint))
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            response = self._request(method, f"{self.endpoint}{path}", headers=headers, json=body,
                                     timeout=timeout)
        except Exception as e:
            raise ServerControlError(_t("error.server_not_answering", endpoint=self.endpoint, e=e)) from e
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except Exception:
                detail = None
            detail = detail or getattr(response, "text", "") or f"HTTP {response.status_code}"
            if response.status_code == 401:
                detail = _t("error.token_refused", detail=detail)
            raise ServerControlError(f"{self.endpoint}: {detail}")
        return response.json()

    def status(self) -> dict:
        """``/api/health`` plus the registry's activity line."""
        health = self._call("GET", "/api/health")
        if not isinstance(health, dict):
            raise ServerControlError(_t("error.unexpected_health_response", endpoint=self.endpoint))
        health["activity"] = self.server.get("activity") or ""
        return health

    def load(self, model: str, on_busy: str = "wait") -> dict:
        """Loads config ``model`` (swapping out another); waits as long as the load takes."""
        if on_busy not in ON_BUSY:
            raise ValueError(_t("error.invalid_on_busy", ON_BUSY=ON_BUSY))
        return self._call("POST", "/api/v1/model/load", {"model": model.strip(), "on_busy": on_busy},
                          timeout=None, protected=True)

    def unload(self, model: Optional[str] = None) -> dict:
        """
        Frees ``model``, or every loaded model when it is empty; ``model`` in the answer is what
        was unloaded (None: nothing) and ``models`` what stays loaded.
        """
        body = {"model": model.strip()} if model and model.strip() else None
        return self._call("POST", "/api/v1/model/unload", body, timeout=120.0, protected=True)
