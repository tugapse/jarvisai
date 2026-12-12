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
    return LocaleService.get_instance().get(f"modules.server.routers.brain.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/brain")


def machine_status(hub: Any) -> Dict[str, Any]:
    """
    This machine's summary: what it has loaded, its engine queue, its GPUs and instance counts.
    ``model`` is the most recently used loaded model; ``models`` lists each loaded model and what
    uses it (``key``, ``busy``, ``generations``, ``agent_runs``, ``slot``, ``idle_seconds``, ``clients``).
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
    ``{relay, brain, error}``. ``brain`` is the summary of the machine that runs inference: this
    server's own, or in relay mode the Brain Server's (null with ``error`` when it does not answer).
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
    enabled: Optional[bool] = None
    model: Optional[str] = None


def _fallback(request: Request):
    hub = getattr(request.app.state, "brain_hub", None)
    fallback = getattr(hub, "fallback", None)
    if fallback is None:
        raise HTTPException(status_code=409, detail="Not a relay server: the fallback only applies in relay mode.")
    return fallback


@router.get("/fallback", dependencies=[Depends(require_device)])
async def fallback_status(request: Request):
    """``{relay, enabled, model, models, loaded, calls, last}``; 409 when not in relay mode."""
    fallback = _fallback(request)
    return await asyncio.to_thread(fallback.status)


@router.put("/fallback")
async def fallback_update(payload: FallbackUpdate, request: Request, device: dict = Depends(require_device)):
    """Turns the fallback on or off and/or chooses its local model; saved in config.json."""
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
    Frees one model (``{"model": key}``) or every model (no body) of the machine that runs
    inference (the System page's Brain panel): this server's, or in relay mode the Brain Server's
    (sent there with this machine's pairing token). 409 while what would be freed is in use, 404
    for a model that is not loaded.
    ``{"status": "unloaded", "model": <key(s) or null>, "models": <still loaded>, "host": ...}``.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.no_model_hub"))
    relay: Optional[str] = getattr(hub, "relay_url", None)
    auth = getattr(request.app.state, "auth", None)
    target = payload.model if payload is not None and payload.model else None
    if relay:
        from ai.modules.server.routers.model_configs import _relay
        kwargs = {"json": {"model": target}} if target else {}
        result = await asyncio.to_thread(_relay, relay, "POST", "/unload", prefix="/api/v1/model", **kwargs)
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
