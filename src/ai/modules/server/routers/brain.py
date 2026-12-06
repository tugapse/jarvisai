"""
/api/v1/brain: the machine that runs the models, for the web client's System page.

No pairing needed: a relay server asks its Brain Server for it without being paired there, so the
answer is a summary only (host name, loaded model, engine queue, GPUs, how many instances run).
Folders, commands and sessions stay behind /api/v1/instances, which needs a paired device.
"""

import asyncio
import socket
from collections import Counter
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request

import ai.functions as func

router = APIRouter(prefix="/api/v1/brain")


def machine_status(hub: Any) -> Dict[str, Any]:
    """This machine's summary: what it has loaded, its engine queue, its GPUs and instance counts."""
    from ai.cli.ps import running_instances
    from ai.services.gpu_advisor import nvidia_gpus

    loaded = bool(hub is not None and getattr(hub.orchestrator, "llm", None) is not None)
    try:
        slot = hub.slot_usage() if hub is not None else None
    except Exception:
        slot = None
    try:
        modes = Counter(str(i.get("mode") or "unknown") for i in running_instances())
    except Exception:
        modes = Counter()
    return {
        "host": socket.gethostname(),
        "model": hub.current_model_id if loaded else None,
        "loaded": loaded,
        "slot": slot,
        "agent_running": bool(getattr(hub, "agent_running", False)) if hub is not None else False,
        "gpus": nvidia_gpus(),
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
        error = ("The Brain Server is too old to report its status: update it." if status == 404
                 else f"The Brain Server did not answer: {e}")
        func.debug(f"Brain status from {relay} failed: {e}")
        return {"relay": relay, "brain": None, "error": error}
    brain = remote.get("brain") if isinstance(remote, dict) else None
    return {"relay": relay, "brain": brain, "error": None if brain else "The Brain Server sent no status."}
