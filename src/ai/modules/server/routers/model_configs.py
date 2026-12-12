"""
/api/v1/model-configs/{key}: read, save, create and delete model config files (web editor).

Writes always go to the user models folder (see services/model_configs.py). A relay server has no
models of its own, so it forwards these calls to its Brain Server with the token this machine got
when it paired there (``ai knowledge sync HOST`` pairs it). The list route is in routers/prompts.py.
"""

import asyncio
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ai.modules.server.routers.auth import require_device
from ai.modules.server.services import model_configs
from ai.modules.server.services.model_configs import ModelConfigError
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.routers.model_configs.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/model-configs", dependencies=[Depends(require_device)])
RELAY_TIMEOUT = 30.0


class ModelConfigContent(BaseModel):
    content: Any


class ModelConfigCreate(BaseModel):
    key: str
    content: Any


def _relay_url(request: Request) -> Optional[str]:
    hub = getattr(request.app.state, "brain_hub", None)
    return getattr(hub, "relay_url", None) if hub is not None else None


def _forget_model_list(request: Request) -> None:
    """The next model listing reads the files again (a relay asks its Brain Server again)."""
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is not None and hasattr(hub, "_relay_cache"):
        hub._relay_cache = None


def _relay(relay_url: str, method: str, path: str, prefix: str = "/api/v1/model-configs", **kwargs) -> Any:
    """
    The same call on the Brain Server, with this machine's pairing token.

    Raises:
        HTTPException: the Brain Server's own error, 502 when it doesn't answer, 409 when this
        machine isn't paired there.
    """
    import httpx
    from ai.services.remote_server import TokenStore, normalize_url

    url = normalize_url(relay_url)
    token = TokenStore().get(url)
    not_paired = (_t("error.not_paired", url=url, url1=url.split('://', 1)[-1]))
    from ai.services.locale_service import language_headers
    headers = {"X-Jarvis-Client": "cli", **language_headers()}   # its errors in the user's language
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = httpx.request(method, f"{url}{prefix}{path}", headers=headers,
                                 timeout=RELAY_TIMEOUT, **kwargs)
    except Exception as e:
        raise HTTPException(status_code=502, detail=_t("error.brain_server_not_answering", url=url, e=e))
    if response.status_code == 401:
        raise HTTPException(status_code=409, detail=not_paired)
    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text or f"HTTP {response.status_code}"}
    if response.status_code >= 400:
        detail = body.get("detail") if isinstance(body, dict) else body
        raise HTTPException(status_code=response.status_code, detail=detail)
    return body


async def _run(request: Request, method: str, path: str, local, *args, json_body: Any = None):
    relay_url = _relay_url(request)
    if relay_url:
        kwargs = {"json": json_body} if json_body is not None else {}
        result = await asyncio.to_thread(_relay, relay_url, method, path, **kwargs)
    else:
        try:
            result = await asyncio.to_thread(local, *args)
        except ModelConfigError as e:
            raise HTTPException(status_code=e.status, detail=e.detail)
    if method != "GET":
        _forget_model_list(request)
    return result


def _audit(request: Request, event: str, **data) -> None:
    auth = getattr(request.app.state, "auth", None)
    device = getattr(request.state, "device", None) or {}
    if auth is not None:
        auth.audit(event, device_id=device.get("device_id"), **data)


@router.get("/{key:path}")
async def read_model_config(key: str, request: Request):
    """A model config file: ``{key, source: user|system, has_default, content}``."""
    return await _run(request, "GET", f"/{key}", model_configs.read, key)


@router.put("/{key:path}")
async def save_model_config(key: str, payload: ModelConfigContent, request: Request):
    """
    Validates and saves a model config to the user folder: ``{key, source, has_default, warnings}``.
    400 ``detail`` is a list of problems. A loaded model keeps its old settings until it is reloaded.
    """
    result = await _run(request, "PUT", f"/{key}", model_configs.save, key, payload.content,
                        json_body={"content": payload.content})
    _audit(request, "model_config_save", key=key)
    return result


@router.post("", status_code=201)
async def create_model_config(payload: ModelConfigCreate, request: Request):
    """Validates and creates a model config in the user folder (409 if the key exists)."""
    result = await _run(request, "POST", "", model_configs.create, payload.key, payload.content,
                        json_body={"key": payload.key, "content": payload.content})
    _audit(request, "model_config_create", key=payload.key)
    return result


@router.delete("/{key:path}")
async def delete_model_config(key: str, request: Request):
    """Deletes the user copy of a model config (a system default then applies again; 409 if built-in only)."""
    result = await _run(request, "DELETE", f"/{key}", model_configs.delete, key)
    _audit(request, "model_config_delete", key=key)
    return result
