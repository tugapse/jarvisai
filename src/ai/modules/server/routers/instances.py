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
    Retrieves a list of all live instances of the process registry.

    This endpoint returns details for every running instance, including its
    uptime and activity text (corresponding to the ACTIVITY column in ``ai ps``).
    It also marks the current server instance with ``self: true``. The ``slot``
    field indicates the server's engine usage (e.g., ``{generating, queued}``)
    or null if the engine does not report it.

    :param request: The FastAPI Request object.
    :return: A dictionary containing the list of instances, the server's PID, and the slot usage.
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