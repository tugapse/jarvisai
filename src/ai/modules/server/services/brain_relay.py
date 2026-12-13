"""Forwards one API call from a relay server to its Brain Server, with the token this machine got
when it paired there (``ai knowledge sync HOST`` pairs it). Used for what only the Brain Server
can do, such as freeing its models.
"""

from typing import Any

from fastapi import HTTPException

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a specific key.

    Args:
        key: The localization key to look up.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.brain_relay.{key}", **kwargs)


RELAY_TIMEOUT = 30.0


def forward(relay_url: str, method: str, path: str, **kwargs) -> Any:
    """
    The same call on the Brain Server (``path`` is the full API path, e.g. ``/api/v1/model/unload``).

    This function forwards an HTTP request to the Brain Server using a stored authentication token.

    Args:
        relay_url: The base URL of the Brain Server.
        method: The HTTP method to use (e.g., "GET", "POST").
        path: The specific API path on the Brain Server.
        **kwargs: Additional keyword arguments to pass to httpx.request (e.g., json, data).

    Returns:
        The JSON response body from the Brain Server.

    Raises:
        HTTPException: If the Brain Server returns an error status code (4xx or 5xx),
                        or if the connection times out (502).
    """
    import httpx
    from ai.services.locale_service import language_headers
    from ai.services.remote_server import TokenStore, normalize_url

    url = normalize_url(relay_url)
    token = TokenStore().get(url)
    headers = {"X-Jarvis-Client": "cli", **language_headers()}   # its errors in the user's language
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = httpx.request(method, f"{url}{path}", headers=headers, timeout=RELAY_TIMEOUT, **kwargs)
    except Exception as e:
        raise HTTPException(status_code=502, detail=_t("error.brain_server_not_answering", url=url, e=e))
    if response.status_code == 401:
        raise HTTPException(status_code=409, detail=_t("error.not_paired", url=url, url1=url.split("://", 1)[-1]))
    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text or f"HTTP {response.status_code}"}
    if response.status_code >= 400:
        detail = body.get("detail") if isinstance(body, dict) else body
        raise HTTPException(status_code=response.status_code, detail=detail)
    return body