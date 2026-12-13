"""
/api/v1/model-configs/{key}: read, save, create and delete model config files (web editor).

They always change this machine's files: writes go to the user models folder (see
services/model_configs.py). A relay server keeps its own configs too (the ``jarvis`` client
configs this machine's CLI uses); its Brain Server's configs are changed on the Brain Server. The
list route is in routers/prompts.py.
"""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ai.modules.server.routers.auth import require_device
from ai.modules.server.services import model_configs
from ai.modules.server.services.model_configs import ModelConfigError

router = APIRouter(prefix="/api/v1/model-configs", dependencies=[Depends(require_device)])


class ModelConfigContent(BaseModel):
    content: Any


class ModelConfigCreate(BaseModel):
    key: str
    content: Any


def _is_relay(request: Request) -> bool:
    hub = getattr(request.app.state, "brain_hub", None)
    return bool(getattr(hub, "relay_url", None)) if hub is not None else False


def _forget_model_list(request: Request) -> None:
    """The next model listing reads the files again (a relay asks its Brain Server again)."""
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is not None and hasattr(hub, "_relay_cache"):
        hub._relay_cache = None


async def _run(request: Request, local, *args, write: bool = False):
    try:
        result = await asyncio.to_thread(local, *args)
    except ModelConfigError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    if write:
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
    return await _run(request, model_configs.read, key)


@router.put("/{key:path}")
async def save_model_config(key: str, payload: ModelConfigContent, request: Request):
    """
    Validates and saves a model config to the user folder: ``{key, source, has_default, warnings}``.
    400 ``detail`` is a list of problems (a Brain Server refuses ``jarvis`` client configs). A
    loaded model keeps its old settings until it is reloaded.
    """
    result = await _run(request, model_configs.save, key, payload.content, _is_relay(request), write=True)
    _audit(request, "model_config_save", key=key)
    return result


@router.post("", status_code=201)
async def create_model_config(payload: ModelConfigCreate, request: Request):
    """Validates and creates a model config in the user folder (409 if the key exists)."""
    result = await _run(request, model_configs.create, payload.key, payload.content, _is_relay(request),
                        write=True)
    _audit(request, "model_config_create", key=payload.key)
    return result


@router.delete("/{key:path}")
async def delete_model_config(key: str, request: Request):
    """Deletes the user copy of a model config (a system default then applies again; 409 if built-in only)."""
    result = await _run(request, model_configs.delete, key, write=True)
    _audit(request, "model_config_delete", key=key)
    return result
