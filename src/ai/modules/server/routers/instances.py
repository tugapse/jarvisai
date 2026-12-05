"""
/api/v1/instances: the JARVIS instances running on the server's machine (what ``ai ps`` shows).

Paired devices only: the list shows folders, commands and sessions of the machine.
"""

import os
from datetime import datetime

from fastapi import APIRouter, Depends, Request

from ai.modules.server.routers.auth import require_device

router = APIRouter(prefix="/api/v1/instances", dependencies=[Depends(require_device)])


@router.get("")
async def list_instances(request: Request):
    """
    Every live instance of the process registry, with ``uptime`` and ``activity_text`` (the
    ACTIVITY column of ``ai ps``) added, and ``self: true`` on this server. ``slot`` is the
    server's engine use (``{generating, queued}``), or null when the engine doesn't report it.
    """
    from ai.cli.ps import activity_text, format_uptime, running_instances
    now = datetime.now()
    me = str(os.getpid())
    instances = []
    for inst in running_instances():
        row = dict(inst)
        row["uptime"] = format_uptime(inst.get("started", ""), now)
        row["activity_text"] = activity_text(inst)
        row["self"] = inst.get("pid") == me
        instances.append(row)
    hub = getattr(request.app.state, "brain_hub", None)
    slot = None
    try:
        slot = hub.slot_usage() if hub is not None else None
    except Exception:
        slot = None
    return {"instances": instances, "server_pid": me, "slot": slot}
