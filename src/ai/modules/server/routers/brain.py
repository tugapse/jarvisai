"""
/api/v1/brain: the machine that runs the models, for the web client's System page.

No pairing needed: a relay server asks its Brain Server for it without being paired there, so the
answer is a summary only (host name, loaded models, engine queue, GPUs, how many instances run).
Folders, commands and sessions stay behind /api/v1/instances, which needs a paired device.

/api/v1/brain/fallback (paired devices): the relay fallback, a local model that answers while the
Brain Server is down (see relay_fallback.py). Same settings as ``ai server fallback``.
"""

import asyncio
import socket
from collections import Counter
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ai.modules.server.routers.auth import require_device
from ai.modules.server.schemas import UnloadModelRequest

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    :param key: The localization key.
    :param kwargs: Keyword arguments to format the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.brain.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/brain")


def machine_status(hub: Any) -> Dict[str, Any]:
    """
    Retrieves a summary of the current machine's status.

    This includes loaded models, engine queue status, GPU information, and instance counts.

    :param hub: The hub object representing the machine's state.
    :return: A dictionary containing the machine's status summary.
    """
    from ai.cli.ps import running_instances
    from ai.services.gpu_advisor import local_gpus

    loaded = bool(hub is not None and getattr(hub.orchestrator, "llm", None) is not None)
    try:
        slot = hub.slot_usage() if hub is not None else None
    except Exception:
        slot = None
    try:
        modes = Counter(str(i.get("mode") or "unknown") for i in running_instances())
    except Exception:
        modes = Counter()
    try:
        models = hub.loaded_models_info() if hub is not None else []
        max_models = hub.max_loaded_models() if hub is not None else 0
    except AttributeError:  # an older hub
        models, max_models = [], 1
    from ai.services.process_manager import ProcessManager
    return {
        "host": socket.gethostname(),
        # This server's activity line: what it does and for whom ("busy: 1 generating · for think: ...").
        "activity": ProcessManager.get_state("activity") or None,
        "model": hub.current_model_id if loaded else None,
        "loaded": loaded,
        "models": models,
        "max_loaded_models": max_models,
        "image_model": getattr(getattr(hub, "image_engine", None), "key", None),
        "slot": slot,
        "agent_running": bool(getattr(hub, "agent_running", False)) if hub is not None else False,
        "gpus": local_gpus(),
        "instances": {"total": sum(modes.values()), "by_mode": dict(sorted(modes.items()))},
    }


@router.get("")
async def brain_status(request: Request):
    """
    Provides the brain status, either for the local machine or a remote relay server.

    If no relay is configured, returns the local machine's summary. If a relay is
    present, it attempts to fetch the Brain Server's status remotely.

    :param request: The FastAPI request object.
    :return: A dictionary containing the relay URL, the brain status (local or remote), and any error encountered.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    relay: Optional[str] = getattr(hub, "relay_url", None)
    if not relay:
        return {"relay": None, "brain": await asyncio.to_thread(machine_status, hub), "error": None}
    try:
        remote = await asyncio.to_thread(hub._relay_get, "/api/v1/brain")
    except Exception as e:
        status = getattr(getattr(e, "response", None), "status_code", None)
        error = (_t("error.brain_server_too_old") if status == 404
                 else _t("error.brain_server_did_not_answer", e=e))
        func.debug(f"Brain status from {relay} failed: {e}")
        return {"relay": relay, "brain": None, "error": error}
    brain = remote.get("brain") if isinstance(remote, dict) else None
    return {"relay": relay, "brain": brain, "error": None if brain else _t("status.brain_server_no_status")}


class FallbackUpdate(BaseModel):
    """
    Schema for updating the relay fallback configuration.
    """
    enabled: Optional[bool] = None
    model: Optional[str] = None


def _fallback(request: Request):
    """
    Retrieves the fallback object from the application state.

    :param request: The FastAPI request object.
    :raises HTTPException: If the server is not in relay mode.
    :return: The fallback object.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    fallback = getattr(hub, "fallback", None)
    if fallback is None:
        raise HTTPException(status_code=409, detail="Not a relay server: the fallback only applies in relay mode.")
    return fallback


@router.get("/fallback", dependencies=[Depends(require_device)])
async def fallback_status(request: Request):
    """
    Retrieves the status of the local fallback model.

    This endpoint requires device authentication and is only available in relay mode.

    :param request: The FastAPI request object.
    :return: The fallback status dictionary.
    """
    fallback = _fallback(request)
    return await asyncio.to_thread(fallback.status)


@router.put("/fallback")
async def fallback_update(payload: FallbackUpdate, request: Request, device: dict = Depends(require_device)):
    """
    Updates the configuration of the relay fallback.

    Allows enabling/disabling the fallback or selecting a specific local model.
    The changes are saved in the configuration.

    :param payload: The FallbackUpdate object containing configuration changes.
    :param request: The FastAPI request object.
    :param device: The authenticated device information.
    :return: The result of the configuration update.
    :raises HTTPException: If the configuration fails due to a FallbackError.
    """
    from ai.modules.server.relay_fallback import FallbackError
    fallback = _fallback(request)
    try:
        result = await asyncio.to_thread(fallback.configure, payload.enabled, payload.model)
    except FallbackError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth = getattr(request.app.state, "auth", None)
    if auth is not None and hasattr(auth, "audit"):
        auth.audit("relay_fallback", device_id=device.get("device_id"), enabled=result["enabled"],
                   model=result["model"])
    return result


@router.post("/unload")
async def brain_unload(request: Request, payload: Optional[UnloadModelRequest] = None,
                       device: dict = Depends(require_device)):
    """
    Unloads a specified model or all loaded models from the inference machine.

    If in relay mode, the request is forwarded to the Brain Server. If local,
    it controls the local hub.

    :param request: The FastAPI request object.
    :param payload: Optional UnloadModelRequest specifying the model key to unload.
    :param device: The authenticated device information.
    :return: A dictionary confirming the unload operation, including status, model, models remaining, and host.
    :raises HTTPException: If the model hub is not available (503) or if the model is in use (409, handled internally by underlying services).
    """
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.no_model_hub"))
    relay: Optional[str] = getattr(hub, "relay_url", None)
    auth = getattr(request.app.state, "auth", None)
    target = payload.model if payload is not None and payload.model else None
    if relay:
        from ai.modules.server.services.brain_relay import forward
        kwargs = {"json": {"model": target}} if target else {}
        result = await asyncio.to_thread(forward, relay, "POST", "/api/v1/model/unload", **kwargs)
        result = result if isinstance(result, dict) else {}
        model, models = result.get("model"), result.get("models")
        host = relay
    else:
        from ai.modules.server.services import model_control
        agents = getattr(request.app.state, "agent_service", None)
        result = await asyncio.to_thread(model_control.unload, hub, agents, target)
        model, models = result["model"], result["models"]
        host = socket.gethostname()
    if auth is not None and hasattr(auth, "audit"):
        auth.audit("brain_unload", device_id=device.get("device_id"), model=model, host=host)
    return {"status": "unloaded", "model": model, "models": models, "host": host}