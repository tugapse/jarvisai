"""Load and unload models on a JARVIS server running on this machine (``ai models load|unload|status``).

The server is found in the process registry (like ``LocalServerFinder``). Loading and unloading
are protected routes: the CLI sends the server's local token (``<pid>.token`` next to its registry
entry, readable only by the same user), so it needs no pairing.
"""

from typing import Callable, List, Optional

from ai.services.local_server import LocalServerFinder, read_local_token
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localization key into a user-facing string.

    Args:
        key: The localization key string.
        **kwargs: Additional arguments to pass to the translation function.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"services.server_control.{key}", **kwargs)


ON_BUSY = ("wait", "fail", "force")


class ServerControlError(Exception):
    """
    Exception raised when the server refuses a request or cannot answer it.

    The message is intended for the end-user.
    """


def _port(endpoint: str) -> str:
    """
    Extracts the port number from a given endpoint URL string.

    Args:
        endpoint: The full endpoint URL string.

    Returns:
        The port number as a string.
    """
    return endpoint.rstrip("/").rsplit(":", 1)[-1]


def pick_server(servers: List[dict], target: Optional[str] = None) -> dict:
    """
    Selects the appropriate server instance from a list based on a target identifier.

    The server is chosen either by matching a specific target (port or endpoint URL)
    or by selecting the only available server if no target is provided.

    Args:
        servers: A list of server registry entries (dictionaries).
        target: An optional string representing the desired port or endpoint URL.

    Returns:
        A dictionary representing the selected server's registry entry.

    Raises:
        ServerControlError: If no servers are running, no server matches the target,
                            or if multiple servers are running and no specific target was provided.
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
    """
    Manages interaction with a single local server instance.

    This class handles finding the server, authenticating with its local token,
    and executing commands like loading or unloading models via HTTP requests.
    """

    def __init__(self, server: dict, token: Optional[str] = None,
                 request: Optional[Callable[..., object]] = None):
        """
        Initializes the ServerControl instance for a specific server.

        Args:
            server: The registry entry dictionary containing server details (endpoint, pid, activity).
            token: The server's local authentication token. If None, it attempts to read it from the registry.
            request: A callable function used to make HTTP requests (e.g., httpx.request). Defaults to httpx.request.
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
        """
        Creates and returns a ServerControl instance by automatically finding the correct local server.

        Args:
            target: Optional target identifier (port or endpoint URL) to look for.
            finder: An optional LocalServerFinder instance to use for server discovery.

        Returns:
            A ServerControl instance connected to the discovered server.
        """
        return cls(pick_server((finder or LocalServerFinder()).servers(), target))

    def _call(self, method: str, path: str, body: Optional[dict] = None, timeout: Optional[float] = 10.0,
              protected: bool = False):
        """
        Executes a raw HTTP request against the connected server endpoint.

        Args:
            method: The HTTP method to use (e.g., "GET", "POST").
            path: The API path relative to the server endpoint.
            body: A dictionary payload to send with the request body.
            timeout: The request timeout in seconds. Defaults to 10.0.
            protected: If True, the request is authenticated using the server's local token.

        Returns:
            The JSON response body parsed as a dictionary.

        Raises:
            ServerControlError: If the request fails due to network issues, server refusal, or authentication failure.
        """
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
        """
        Retrieves the operational status of the server.

        This combines the health check from the server's API with the server's activity status
        from the process registry.

        Returns:
            A dictionary containing the server's health status and activity log.

        Raises:
            ServerControlError: If the server returns an unexpected response for the health check.
        """
        health = self._call("GET", "/api/health")
        if not isinstance(health, dict):
            raise ServerControlError(_t("error.unexpected_health_response", endpoint=self.endpoint))
        health["activity"] = self.server.get("activity") or ""
        return health

    def load(self, model: str, on_busy: str = "wait") -> dict:
        """
        Initiates the loading of a specified model configuration onto the server.

        This operation is protected and will wait for the load process to complete based on the `on_busy` setting.

        Args:
            model: The name or identifier of the model configuration to load.
            on_busy: How to handle the server while loading (must be one of "wait", "fail", or "force"). Defaults to "wait".

        Returns:
            A dictionary containing the result of the model loading operation.

        Raises:
            ValueError: If `on_busy` is not one of the allowed values.
            ServerControlError: If the server rejects the request or fails to load the model.
        """
        if on_busy not in ON_BUSY:
            raise ValueError(_t("error.invalid_on_busy", ON_BUSY=ON_BUSY))
        return self._call("POST", "/api/v1/model/load", {"model": model.strip(), "on_busy": on_busy},
                          timeout=None, protected=True)

    def unload(self, model: Optional[str] = None) -> dict:
        """
        Frees a specified model or all loaded models.

        If a specific `model` name is provided, only that model is unloaded. If `model` is None,
        all currently loaded models are unloaded.

        Args:
            model: The name of the model to unload. If None, all models are unloaded.

        Returns:
            A dictionary detailing which model(s) were unloaded and which models remain loaded.

        Raises:
            ServerControlError: If the server rejects the request or fails during unloading.
        """
        body = {"model": model.strip()} if model and model.strip() else None
        return self._call("POST", "/api/v1/model/unload", body, timeout=120.0, protected=True)