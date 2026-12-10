"""
/api/v1/agent/*: run agent pipelines (tasks, tools) from a web client.

Every route needs a paired device (see routers/auth.py). See services/agent_runs.py.
"""

import asyncio
import json
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ai.modules.server.routers.auth import require_device
from ai.modules.server.services.agent_runs import AgentApiError, AgentRunService
from ai.modules.server.services.attached_sessions import AttachedSessionHub
from ai.modules.server.services.auth import LOCAL_DEVICE_ID
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.routers.agent.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/agent", dependencies=[Depends(require_device)])
HEARTBEAT_SECONDS = 5


class AgentRunRequest(BaseModel):
    prompt: str = ""
    pipeline: Optional[str] = None
    task: Optional[str] = None
    model: Optional[str] = None
    session_id: Optional[str] = None
    cwd: Optional[str] = None
    # When `model` differs from the loaded one and chats still use it: wait (default) | fail | force
    on_busy: Optional[Literal["wait", "fail", "force"]] = None
    # Extra instructions appended to every agent's system prompt of the run (a client's persona).
    system_prompt: Optional[str] = None
    # "compact": compress the context of session_id and consolidate memory (the TUI's /compact).
    action: Optional[Literal["run", "compact"]] = None


class PermissionAnswer(BaseModel):
    request_id: str
    decision: str  # yes | no | always
    totp: Optional[str] = None  # authenticator code, for events with needs_totp


def _service(request: Request) -> AgentRunService:
    service: Optional[AgentRunService] = getattr(request.app.state, "agent_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail=_t("error.agent_api_not_configured"))
    return service


def _audit(request: Request, event: str, **data) -> None:
    auth = getattr(request.app.state, "auth", None)
    device = getattr(request.state, "device", None) or {}
    if auth is not None:
        auth.audit(event, device_id=device.get("device_id"), **data)


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/pipelines")
async def pipelines(request: Request):
    """Pipelines a run may use: name, title, description, entry point, agents and their tools."""
    return _service(request).list_pipelines()


class PipelineContent(BaseModel):
    content: Any


class PipelineCreate(BaseModel):
    name: str
    content: Any


def _pipeline_call(fn, *args):
    from ai.modules.server.services.pipelines import PipelineError
    try:
        return fn(*args)
    except PipelineError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


def _tools(request: Request) -> list:
    from ai.agents.agent_orchestrator import get_hil_tools
    from ai.modules.server.services import pipelines
    service = _service(request)
    return pipelines.list_tools(service.modules, get_hil_tools(), service.totp_tools())


@router.get("/tools")
async def tools(request: Request):
    """Tools a pipeline agent can use: ``[{name, description, needs_permission, needs_totp}]``."""
    return await asyncio.to_thread(_tools, request)


@router.get("/pipelines/{name}")
async def pipeline(name: str, request: Request):
    """A pipeline file: ``{name, source: user|system, content}``."""
    from ai.modules.server.services import pipelines
    _service(request)
    return _pipeline_call(pipelines.read, name)


@router.put("/pipelines/{name}")
async def save_pipeline(name: str, payload: PipelineContent, request: Request):
    """
    Validates and overwrites a pipeline in the folder it came from: ``{name, source, warnings}``.
    400 ``detail`` is a list of problems; ``warnings`` lists tools no active module provides.
    """
    from ai.modules.server.services import pipelines
    known = {t["name"] for t in await asyncio.to_thread(_tools, request)}
    result = _pipeline_call(pipelines.save, name, payload.content, known)
    _audit(request, "pipeline_save", name=name, source=result["source"])
    return result


@router.post("/pipelines", status_code=201)
async def create_pipeline(payload: PipelineCreate, request: Request):
    """Validates and creates a pipeline in the user folder (409 if the name exists)."""
    from ai.modules.server.services import pipelines
    known = {t["name"] for t in await asyncio.to_thread(_tools, request)}
    result = _pipeline_call(pipelines.create, payload.name, payload.content, known)
    _audit(request, "pipeline_create", name=payload.name)
    return result


@router.delete("/pipelines/{name}")
async def delete_pipeline(name: str, request: Request):
    """Deletes a pipeline (not ``default``; 409 while a run uses it)."""
    from ai.modules.server.services import pipelines
    service = _service(request)
    if service.uses_pipeline(name):
        raise HTTPException(status_code=409, detail=_t("error.pipeline_in_use", name=name))
    result = _pipeline_call(pipelines.delete, name)
    _audit(request, "pipeline_delete", name=name, source=result["source"])
    return result


@router.get("/tasks")
async def tasks(request: Request):
    """Task templates (user task folder); a run's ``task`` takes one of these names."""
    return _service(request).list_tasks()


@router.get("/tasks/{name:path}")
async def task(name: str, request: Request):
    service = _service(request)
    return {"name": name, "content": _call(service.read_task, name)}


@router.get("/sessions")
async def sessions(request: Request, cwd: Optional[str] = None):
    """Saved sessions of runs in ``cwd`` (relative to the workspace), newest first:
    ``[{session_id, user_request, last_user_message, updated_at, turns, iteration}]``."""
    return _call(_service(request).list_sessions, cwd)


@router.get("/sessions/{session_id}")
async def session(session_id: str, request: Request, cwd: Optional[str] = None):
    """A saved session's conversation: ``{session_id, transcript: [{role, agent, text}]}``."""
    return _call(_service(request).read_session, session_id, cwd)


class MkdirRequest(BaseModel):
    path: str


@router.get("/workspace")
async def workspace(request: Request):
    """
    Where runs can work: ``{default, home, recent:[{path, updated_at}], root, default_cwd}``.
    A run's ``cwd`` is any absolute folder (``recent`` = folders with saved sessions, newest
    first), or a path relative to ``default`` (``root`` and ``default_cwd`` are for older clients).
    """
    return _service(request).workspace_info()


@router.get("/fs/list")
async def fs_list(request: Request, path: str, hidden: bool = False):
    """Any folder's entries: ``{path, parent, entries:[{name, type, modified, size?}]}``, folders first."""
    return _call(_service(request).list_folder, path, hidden)


@router.post("/fs/mkdir", status_code=201)
async def fs_mkdir(payload: MkdirRequest, request: Request):
    """Creates an absolute folder (and missing parents)."""
    created = _call(_service(request).make_folder, payload.path)
    _audit(request, "fs_mkdir", path=created)
    return {"path": created}


@router.get("/workspace/list")
async def workspace_list(request: Request, path: str = ""):
    """Folders and files under ``path`` (relative to the workspace root), folders first."""
    return _call(_service(request).list_workspace, path)


@router.post("/workspace/mkdir", status_code=201)
async def workspace_mkdir(payload: MkdirRequest, request: Request):
    """Creates a folder (and missing parents) inside the workspace."""
    created = _call(_service(request).make_workspace_dir, payload.path)
    _audit(request, "workspace_mkdir", path=created)
    return {"path": created}


@router.post("/runs")
async def start_run(payload: AgentRunRequest, request: Request):
    """
    Starts a run and streams its events as SSE (first ``run`` with run_id and session_id) until
    a ``done`` event and ``[DONE]``. Every event has a ``seq``. Closing the stream does not stop
    the run: reattach with ``GET /runs/{run_id}/events?after=<seq>``, stop it with ``/cancel``.
    """
    service = _service(request)
    run = await asyncio.to_thread(
        _call, service.start, payload.prompt, payload.pipeline, payload.task,
        payload.model, payload.session_id, payload.cwd, payload.on_busy, payload.system_prompt, payload.action)
    _audit(request, "agent_run", run_id=run.run_id, session_id=run.session_id,
           pipeline=payload.pipeline or "default", task=payload.task, model=payload.model, cwd=payload.cwd,
           action=payload.action or "run")

    return StreamingResponse(_stream(run, 0), media_type="text/event-stream")


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, after: int = 0):
    """
    Replays a run's events with ``seq > after``, then streams new ones until ``done`` and
    ``[DONE]`` (a finished run replays and closes). Any number of viewers; disconnecting never
    cancels. 404 for an unknown run or one replaced by a newer run.
    """
    run = _call(_service(request).get, run_id)
    return StreamingResponse(_stream(run, after), media_type="text/event-stream")


async def _stream(run, after: int):
    """SSE of ``run``'s log from ``after``; a comment every HEARTBEAT_SECONDS keeps proxies open."""
    idle = 0.0
    while True:
        events, closed = await asyncio.to_thread(run.events_after, after, 0.5)
        for event in events:
            yield _sse(event)
        if events:
            after, idle = events[-1]["seq"], 0.0
        if closed:
            break
        if not events:
            idle += 0.5
            if idle >= HEARTBEAT_SECONDS:
                idle = 0.0
                yield ": ping\n\n"
    yield (_t("status.stream_done") + "\n\n")


@router.get("/runs")
async def list_runs(request: Request):
    """Runs in progress and recently finished, newest first: ``{max_runs, runs: [...]}``."""
    return _service(request).list_runs()


@router.get("/runs/current")
async def current_run(request: Request):
    """
    The run in progress, so a client that lost its stream can reattach, show it and cancel it:
    ``{"active": true, run_id, session_id, pipeline, started, cwd, model, prompt, last_seq,
    pending_permissions:[...]}``, or ``{"active": false, "last": {run_id, session_id, cwd,
    pipeline, started, finished, reason, last_seq} | null}``.
    """
    return _service(request).current_info()


@router.post("/runs/{run_id}/permission")
async def permission(run_id: str, payload: PermissionAnswer, request: Request):
    """Answers a ``permission`` event: decision yes, no or always (always = for the rest of the run)."""
    service = _service(request)
    try:
        service.answer_permission(run_id, payload.request_id, payload.decision, payload.totp)
    except AgentApiError as e:
        auth = getattr(request.app.state, "auth", None)
        if e.status == 401 and auth is not None:
            # Wrong codes count towards the per-IP rate limit, like failed logins.
            auth.fail(request.client.host if request.client else "", 401, e.detail, kind="totp")
        raise HTTPException(status_code=e.status, detail=e.detail)
    _audit(request, "agent_permission", run_id=run_id, request_id=payload.request_id, decision=payload.decision,
           totp=bool(payload.totp) or None)
    return {"status": "ok"}


@router.post("/runs/{run_id}/cancel")
async def cancel(run_id: str, request: Request):
    """Stops the run at the next safe point; the stream then ends with ``done`` / ``cancelled``."""
    service = _service(request)
    _call(service.cancel, run_id)
    _audit(request, "agent_cancel", run_id=run_id)
    return {"status": "cancelling"}


# --- sessions attached from this machine's CLI (see services/attached_sessions.py) ---------

class AttachRequest(BaseModel):
    session_id: str
    cwd: str
    pipeline: Optional[str] = None
    model: Optional[str] = None
    pid: Optional[int] = None


class AttachUpdate(BaseModel):
    session_id: Optional[str] = None
    pipeline: Optional[str] = None
    model: Optional[str] = None


class AttachEvents(BaseModel):
    events: list = []


class AttachMessage(BaseModel):
    text: str


def _hub(request: Request) -> AttachedSessionHub:
    hub: Optional[AttachedSessionHub] = getattr(request.app.state, "attached_sessions", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.attached_sessions_not_configured"))
    return hub


def _cli_hub(request: Request) -> AttachedSessionHub:
    """The hub, for routes only this machine's CLI (the ``local-cli`` device) may call."""
    device = getattr(request.state, "device", None) or {}
    if device.get("device_id") != LOCAL_DEVICE_ID:
        raise HTTPException(status_code=403, detail=_t("error.only_cli_can_attach"))
    return _hub(request)


@router.post("/attached", status_code=201)
async def attach(payload: AttachRequest, request: Request):
    """CLI: attaches a running ``ai agent`` session; returns ``{attach_id}``."""
    session = _call(_cli_hub(request).register, payload.session_id, payload.cwd, payload.pipeline,
                    payload.model, payload.pid)
    _audit(request, "agent_attach", attach_id=session.attach_id, session_id=session.session_id, cwd=session.cwd)
    return {"attach_id": session.attach_id}


@router.patch("/attached/{attach_id}")
async def attach_update(attach_id: str, payload: AttachUpdate, request: Request):
    """CLI: the session switched (``/new``, ``/resume``), or its pipeline or model changed."""
    session = _call(_cli_hub(request).update, attach_id, payload.session_id, payload.pipeline, payload.model)
    return session.info()


@router.post("/attached/{attach_id}/events")
async def attach_events(attach_id: str, payload: AttachEvents, request: Request):
    """CLI: appends events (also a heartbeat); returns ``{last_seq}``."""
    return {"last_seq": _call(_cli_hub(request).push, attach_id, payload.events)}


@router.get("/attached/{attach_id}/inbox")
async def attach_inbox(attach_id: str, request: Request, wait: float = 25):
    """CLI: long-polls the web's commands: ``[{type: message|permission|cancel, ...}]``."""
    hub = _cli_hub(request)
    return await asyncio.to_thread(_call, hub.take_inbox, attach_id, wait)


@router.delete("/attached/{attach_id}")
async def detach(attach_id: str, request: Request):
    """CLI: the session closed."""
    _cli_hub(request).detach(attach_id)
    _audit(request, "agent_detach", attach_id=attach_id)
    return {"status": "ok"}


@router.get("/attached")
async def attached(request: Request):
    """
    Sessions running in this machine's CLI: ``[{attach_id, session_id, cwd, pipeline, model, pid,
    started, busy, last_seq, pending_permissions}]``, newest first.
    """
    return _hub(request).list()


@router.get("/attached/{attach_id}/events")
async def attached_events(attach_id: str, request: Request, after: int = 0):
    """
    Replays an attached session's events with ``seq > after`` and streams new ones (same shape as
    ``/runs/{id}/events``) until the CLI detaches (``[DONE]``). 404 when it is not attached.
    """
    session = _call(_hub(request).get, attach_id)
    return StreamingResponse(_stream(session, after), media_type="text/event-stream")


@router.post("/attached/{attach_id}/message")
async def attached_message(attach_id: str, payload: AttachMessage, request: Request):
    """Sends the next message to the CLI session (409 while it runs a turn)."""
    _call(_hub(request).send_message, attach_id, payload.text)
    _audit(request, "agent_attached_message", attach_id=attach_id)
    return {"status": "sent"}


@router.post("/attached/{attach_id}/permission")
async def attached_permission(attach_id: str, payload: PermissionAnswer, request: Request):
    """Answers a ``permission`` event of the CLI session (TOTP rules as for a run)."""
    try:
        decision = _hub(request).answer_permission(attach_id, payload.request_id, payload.decision, payload.totp)
    except AgentApiError as e:
        auth = getattr(request.app.state, "auth", None)
        if e.status == 401 and auth is not None:
            auth.fail(request.client.host if request.client else "", 401, e.detail, kind="totp")
        raise HTTPException(status_code=e.status, detail=e.detail)
    _audit(request, "agent_attached_permission", attach_id=attach_id, request_id=payload.request_id,
           decision=decision, totp=bool(payload.totp) or None)
    return {"status": "ok"}


@router.post("/attached/{attach_id}/cancel")
async def attached_cancel(attach_id: str, request: Request):
    """Interrupts the CLI session's current turn."""
    _call(_hub(request).cancel, attach_id)
    _audit(request, "agent_attached_cancel", attach_id=attach_id)
    return {"status": "cancelling"}


def _sse(event: dict) -> str:
    return (_t("status.sse_data", event=json.dumps(event, ensure_ascii=False)) + "\n\n")
