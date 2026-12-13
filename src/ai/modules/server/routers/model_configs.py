"""/api/v1/model-configs/{key}: read, save, create and delete model config files (web editor).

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
    """
    Represents the content payload for model configuration updates.

    Attributes:
        content: The actual content data for the model configuration.
    """
    content: Any


class ModelConfigCreate(BaseModel):
    """
    Represents the payload for creating a new model configuration.

    Attributes:
        key: The unique identifier key for the model configuration.
        content: The content data to be associated with the new key.
    """
    key: str
    content: Any


def _is_relay(request: Request) -> bool:
    """
    Checks if the current request is originating from a relay server.

    Args:
        request: The incoming FastAPI request object.

    Returns:
        bool: True if the request is from a relay, False otherwise.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    return bool(getattr(hub, "relay_url", None)) if hub is not None else False


def _forget_model_list(request: Request) -> None:
    """
    Invalidates the model listing cache on the Brain Hub.

    This forces subsequent model listings (e.g., from a relay) to re-read the files.

    Args:
        request: The incoming FastAPI request object.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is not None and hasattr(hub, "_relay_cache"):
        hub._relay_cache = None


async def _run(request: Request, local, *args, write: bool = False):
    """
    Executes a local synchronous function in a separate thread to prevent blocking the event loop.

    Handles ModelConfigError exceptions by translating them into HTTP exceptions.

    Args:
        request: The incoming FastAPI request object, used to check for relay status.
        local: The synchronous function to execute (e.g., model_configs.read).
        *args: Positional arguments to pass to the local function.
        write: If True, calls _forget_model_list after successful execution.

    Returns:
        The result returned by the local function.

    Raises:
        HTTPException: If the local function raises a ModelConfigError.
    """
    try:
        result = await asyncio.to_thread(local, *args)
    except ModelConfigError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    if write:
        _forget_model_list(request)
    return result


def _audit(request: Request, event: str, **data) -> None:
    """
    Records an audit log entry for the performed action.

    Args:
        request: The incoming FastAPI request object, containing authentication and device state.
        event: A string describing the event that occurred (e.g., "model_config_save").
        **data: Arbitrary keyword arguments containing context data for the audit log (e.g., key=key).
    """
    auth = getattr(request.app.state, "auth", None)
    device = getattr(request.state, "device", None) or {}
    if auth is not None:
        auth.audit(event, device_id=device.get("device_id"), **data)


@router.get("/{key:path}")
async def read_model_config(key: str, request: Request):
    """
    Reads a specific model configuration file.

    The configuration is returned as a dictionary containing:
    {key, source: user|system, has_default, content}.

    Args:
        key: The unique key of the model configuration to read.
        request: The incoming FastAPI request object.

    Returns:
        The model configuration data.
    """
    return await _run(request, model_configs.read, key)


@router.put("/{key:path}")
async def save_model_config(key: str, payload: ModelConfigContent, request: Request):
    """
    Validates and saves a model configuration to the user folder.

    Args:
        key: The unique key of the model configuration to save.
        payload: The ModelConfigContent object containing the new content.
        request: The incoming FastAPI request object.

    Returns:
        The result of the save operation.

    Raises:
        HTTPException: If validation fails or an error occurs during saving.
    """
    result = await _run(request, model_configs.save, key, payload.content, _is_relay(request), write=True)
    _audit(request, "model_config_save", key=key)
    return result


@router.post("", status_code=201)
async def create_model_config(payload: ModelConfigCreate, request: Request):
    """
    Validates and creates a new model configuration in the user folder.

    Args:
        payload: The ModelConfigCreate object containing the key and content.
        request: The incoming FastAPI request object.

    Returns:
        The result of the creation operation (201 Created).

    Raises:
        HTTPException: If the key already exists (409 Conflict) or other errors occur.
    """
    result = await _run(request, model_configs.create, payload.key, payload.content, _is_relay(request),
                        write=True)
    _audit(request, "model_config_create", key=payload.key)
    return result


@router.delete("/{key:path}")
async def delete_model_config(key: str, request: Request):
    """
    Deletes the user copy of a model configuration.

    Note: Deleting a user copy allows the system default configuration to apply again.

    Args:
        key: The unique key of the model configuration to delete.
        request: The incoming FastAPI request object.

    Returns:
        The result of the deletion operation.

    Raises:
        HTTPException: If the configuration is built-in only and cannot be deleted (409 Conflict).
    """
    result = await _run(request, model_configs.delete, key, write=True)
    _audit(request, "model_config_delete", key=key)
    return result