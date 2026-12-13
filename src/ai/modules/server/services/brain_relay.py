"""
Forwards one API call from a relay server to its Brain Server, with the token this machine got
when it paired there (``ai knowledge sync HOST`` pairs it). Used for what only the Brain Server
can do, such as freeing its models.
"""

from typing import Any

from fastapi import HTTPException

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.brain_relay.{key}", **kwargs)


RELAY_TIMEOUT = 30.0


def forward(relay_url: str, method: str, path: str, **kwargs) -> Any:
    """
    The same call on the Brain Server (``path`` is the full API path, e.g. ``/api/v1/model/unload``).

    Raises:
        HTTPException: the Brain Server's own error, 502 when it doesn't answer, 409 when this
        machine isn't paired there.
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
