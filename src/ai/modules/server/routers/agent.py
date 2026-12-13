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
    """
    Retrieves a localized string based on a key.

    :param key: The localization key.
    :param kwargs: Keyword arguments to format the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.agent.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/agent", dependencies=[Depends(require_device)])
HEARTBEAT_SECONDS = 5


class AgentRunRequest(BaseModel):
    """
    Defines the request payload for starting an agent run.

    :param prompt: The initial prompt given to the agent.
    :param pipeline: The name of the pipeline to use for the run.
    :param task: The name of the task template to use.
    :param model: The language model to use for the run.
    :param session_id: An optional ID to resume a previous session.
    :param cwd: The current working directory for the run.
    :param on_busy: Defines behavior when the requested model is busy ("wait", "fail", "force").
    :param system_prompt: Extra instructions appended to the agent's system prompt (client persona).
    :param action: The action to perform on a session ("run" or "compact").
    """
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
    """
    Defines the response payload for answering a permission request from an agent.

    :param request_id: The unique ID of the permission request.
    :param decision: The decision made ("yes", "no", or "always").
    :param totp: Optional authenticator code required for certain events.
    """
    request_id: str
    decision: str  # yes | no | always
    totp: Optional[str] = None  # authenticator code, for events with needs_totp


def _service(request: Request) -> AgentRunService:
    """
    Retrieves the configured AgentRunService instance from the application state.

    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the agent service is not configured (503).
    :return: The AgentRunService instance.
    """
    service: Optional[AgentRunService] = getattr(request.app.state, "agent_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail=_t("error.agent_api_not_configured"))
    return service


def _audit(request: Request, event: str, **data) -> None:
    """
    Logs an audit event associated with the current request.

    :param request: The incoming FastAPI request object.
    :param event: The type of event being audited (e.g., "agent_run").
    :param data: Arbitrary keyword arguments containing event-specific data (e.g., run_id, name).
    """
    auth = getattr(request.app.state, "auth", None)
    device = getattr(request.state, "device", None) or {}
    if auth is not None:
        auth.audit(event, device_id=device.get("device_id"), **data)


def _call(fn, *args, **kwargs):
    """
    Executes a function call, catching specific AgentApiError exceptions and translating them
    into FastAPI HTTPExceptions.

    :param fn: The function to call.
    :param args: Positional arguments for the function.
    :param kwargs: Keyword arguments for the function.
    :raises HTTPException: If the called function raises an AgentApiError.
    :return: The result of the function call.
    """
    try:
        return fn(*args, **kwargs)
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/pipelines")
async def pipelines(request: Request):
    """
    Lists all available pipelines.

    :param request: The incoming FastAPI request object.
    :return: A list of available pipeline definitions.
    """
    return _service(request).list_pipelines()


class PipelineContent(BaseModel):
    """
    A container for the content of a pipeline.

    :param content: The actual content of the pipeline (Any type).
    """
    content: Any


class PipelineCreate(BaseModel):
    """
    Defines the payload for creating a new pipeline.

    :param name: The desired name for the new pipeline.
    :param content: The content definition of the pipeline.
    """
    name: str
    content: Any


def _pipeline_call(fn, *args):
    """
    Executes a function call related to pipelines, catching PipelineError and raising HTTPException.

    :param fn: The pipeline service function to call.
    :param args: Arguments for the pipeline service function.
    :raises HTTPException: If the pipeline service raises a PipelineError.
    :return: The result of the pipeline service function.
    """
    from ai.modules.server.services.pipelines import PipelineError
    try:
        return fn(*args)
    except PipelineError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


def _tools(request: Request) -> list:
    """
    Gathers a comprehensive list of all available tools for agents.

    :param request: The incoming FastAPI request object.
    :return: A list of dictionaries, where each dictionary describes an available tool.
    """
    from ai.agents.agent_orchestrator import get_hil_tools
    from ai.modules.server.services import pipelines
    service = _service(request)
    return pipelines.list_tools(service.modules, get_hil_tools(), service.totp_tools())


@router.get("/tools")
async def tools(request: Request):
    """
    Retrieves a list of all tools that an agent pipeline can utilize.

    :param request: The incoming FastAPI request object.
    :return: A list of tool definitions.
    """
    return await asyncio.to_thread(_tools, request)


@router.get("/pipelines/{name}")
async def pipeline(name: str, request: Request):
    """
    Retrieves the content of a specific pipeline by name.

    :param name: The name of the pipeline to fetch.
    :param request: The incoming FastAPI request object.
    :return: A dictionary containing the pipeline's name and content.
    """
    from ai.modules.server.services import pipelines
    _service(request)
    return _pipeline_call(pipelines.read, name)


@router.put("/pipelines/{name}")
async def save_pipeline(name: str, payload: PipelineContent, request: Request):
    """
    Validates and overwrites an existing pipeline definition.

    :param name: The name of the pipeline to update.
    :param payload: The content payload containing the new pipeline definition.
    :param request: The incoming FastAPI request object.
    :return: The result of the save operation, including source information.
    """
    from ai.modules.server.services import pipelines
    known = {t["name"] for t in await asyncio.to_thread(_tools, request)}
    result = _pipeline_call(pipelines.save, name, payload.content, known)
    _audit(request, "pipeline_save", name=name, source=result["source"])
    return result


@router.post("/pipelines", status_code=201)
async def create_pipeline(payload: PipelineCreate, request: Request):
    """
    Validates and creates a new pipeline in the user's designated folder.

    :param payload: The payload containing the new pipeline's name and content.
    :param request: The incoming FastAPI request object.
    :return: The result of the creation operation.
    """
    from ai.modules.server.services import pipelines
    known = {t["name"] for t in await asyncio.to_thread(_tools, request)}
    result = _pipeline_call(pipelines.create, payload.name, payload.content, known)
    _audit(request, "pipeline_create", name=payload.name)
    return result


@router.delete("/pipelines/{name}")
async def delete_pipeline(name: str, request: Request):
    """
    Deletes a pipeline definition.

    :param name: The name of the pipeline to delete.
    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the pipeline is currently in use by an active run (409).
    :return: The result of the deletion operation.
    """
    from ai.modules.server.services import pipelines
    service = _service(request)
    if service.uses_pipeline(name):
        raise HTTPException(status_code=409, detail=_t("error.pipeline_in_use", name=name))
    result = _pipeline_call(pipelines.delete, name)
    _audit(request, "pipeline_delete", name=name, source=result["source"])
    return result


@router.get("/tasks")
async def tasks(request: Request):
    """
    Lists all available task templates stored in the user's task folder.

    :param request: The incoming FastAPI request object.
    :return: A list of available task templates.
    """
    return _service(request).list_tasks()


@router.get("/tasks/{name:path}")
async def task(name: str, request: Request):
    """
    Retrieves the content and name of a specific task template.

    :param name: The path/name of the task template.
    :param request: The incoming FastAPI request object.
    :return: A dictionary containing the task's name and content.
    """
    service = _service(request)
    return {"name": name, "content": _call(service.read_task, name)}


@router.get("/sessions")
async def sessions(request: Request, cwd: Optional[str] = None):
    """
    Lists saved sessions of past runs within a specified working directory.

    :param request: The incoming FastAPI request object.
    :param cwd: Optional directory path to scope the session listing.
    :return: A list of session summaries.
    """
    return _call(_service(request).list_sessions, cwd)


@router.get("/sessions/{session_id}")
async def session(session_id: str, request: Request, cwd: Optional[str] = None):
    """
    Retrieves the full transcript of a saved session.

    :param session_id: The ID of the session to retrieve.
    :param request: The incoming FastAPI request object.
    :param cwd: Optional directory path to scope the session retrieval.
    :return: A dictionary containing the session ID and its transcript.
    """
    return _call(_service(request).read_session, session_id, cwd)


class MkdirRequest(BaseModel):
    """
    Payload for requesting the creation of a directory.

    :param path: The absolute path of the directory to create.
    """
    path: str


@router.get("/workspace")
async def workspace(request: Request):
    """
    Provides information about the agent's workspace structure.

    :param request: The incoming FastAPI request object.
    :return: A dictionary detailing workspace information, including default, root, and recent paths.
    """
    return _service(request).workspace_info()


@router.get("/fs/list")
async def fs_list(request: Request, path: str, hidden: bool = False):
    """
    Lists the contents (files and folders) of a specified filesystem path.

    :param request: The incoming FastAPI request object.
    :param path: The path to list contents from.
    :param hidden: Whether to include hidden files/folders.
    :return: A list of entries in the specified path.
    """
    return _call(_service(request).list_folder, path, hidden)


@router.post("/fs/mkdir", status_code=201)
async def fs_mkdir(payload: MkdirRequest, request: Request):
    """
    Creates a new, absolute folder, including any necessary missing parent directories.

    :param payload: The request containing the path to create.
    :param request: The incoming FastAPI request object.
    :return: A dictionary confirming the path that was created.
    """
    created = _call(_service(request).make_folder, payload.path)
    _audit(request, "fs_mkdir", path=created)
    return {"path": created}


@router.get("/workspace/list")
async def workspace_list(request: Request, path: str = ""):
    """
    Lists folders and files within the workspace, relative to the workspace root.

    :param request: The incoming FastAPI request object.
    :param path: The relative path within the workspace to list.
    :return: A list of workspace entries.
    """
    return _call(_service(request).list_workspace, path)


@router.post("/workspace/mkdir", status_code=201)
async def workspace_mkdir(payload: MkdirRequest, request: Request):
    """
    Creates a new folder inside the agent's workspace, including any necessary missing parent directories.

    :param payload: The request containing the path to create within the workspace.
    :param request: The incoming FastAPI request object.
    :return: A dictionary confirming the path that was created.
    """
    created = _call(_service(request).make_workspace_dir, payload.path)
    _audit(request, "workspace_mkdir", path=created)
    return {"path": created}


@router.post("/runs")
async def start_run(payload: AgentRunRequest, request: Request):
    """
    Initiates a new agent run and streams its events as Server-Sent Events (SSE).

    :param payload: The configuration for the run (prompt, pipeline, model, etc.).
    :param request: The incoming FastAPI request object.
    :return: A StreamingResponse object yielding SSE events until the run is done or cancelled.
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
    Replays past events or streams new events for a specific run.

    :param run_id: The ID of the run whose events are requested.
    :param request: The incoming FastAPI request object.
    :param after: The sequence number (seq) after which events should start being streamed.
    :return: A StreamingResponse object yielding SSE events.
    """
    run = _call(_service(request).get, run_id)
    return StreamingResponse(_stream(run, after), media_type="text/event-stream")


async def _stream(run, after: int):
    """
    Generator function that streams the log events of a run via SSE.

    :param run: The AgentRun object being streamed.
    :param after: The starting sequence number for the stream.
    :yields: SSE formatted strings for each event.
    """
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
    yield "data: [DONE]\n\n"


@router.get("/runs")
async def list_runs(request: Request):
    """
    Lists all currently running and recently finished agent runs.

    :param request: The incoming FastAPI request object.
    :return: A dictionary containing the maximum number of runs and a list of runs.
    """
    return _service(request).list_runs()


@router.get("/runs/current")
async def current_run(request: Request):
    """
    Retrieves the status of the currently active agent run.

    :param request: The incoming FastAPI request object.
    :return: A dictionary indicating if a run is active, or details of the last run if none is active.
    """
    return _service(request).current_info()


@router.post("/runs/{run_id}/permission")
async def permission(run_id: str, payload: PermissionAnswer, request: Request):
    """
    Submits an answer to a permission request generated by a running agent.

    :param run_id: The ID of the run requiring the permission.
    :param payload: The answer containing the decision and optional TOTP.
    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the permission answer fails (e.g., authentication error).
    :return: A status confirmation dictionary.
    """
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
    """
    Sends a cancellation signal to a running agent session.

    :param run_id: The ID of the run to cancel.
    :param request: The incoming FastAPI request object.
    :return: A status confirmation dictionary.
    """
    service = _service(request)
    _call(service.cancel, run_id)
    _audit(request, "agent_cancel", run_id=run_id)
    return {"status": "cancelling"}


# --- sessions attached from this machine's CLI (see services/attached_sessions.py) ---------

class AttachRequest(BaseModel):
    """
    Payload used by the CLI to attach to a running agent session.

    :param session_id: The ID of the session to attach to.
    :param cwd: The working directory for the attached session.
    :param pipeline: Optional pipeline name to use for the attachment.
    :param model: Optional model name to use for the attachment.
    :param pid: Optional process ID of the running agent.
    """
    session_id: str
    cwd: str
    pipeline: Optional[str] = None
    model: Optional[str] = None
    pid: Optional[int] = None


class AttachUpdate(BaseModel):
    """
    Payload used by the CLI to update parameters of an attached session.

    :param session_id: Optional session ID to update.
    :param pipeline: Optional pipeline name to change.
    :param model: Optional model name to change.
    """
    session_id: Optional[str] = None
    pipeline: Optional[str] = None
    model: Optional[str] = None


class AttachEvents(BaseModel):
    """
    Payload used by the CLI to push events from the web server to the CLI.

    :param events: A list of events to append to the session log.
    """
    events: list = []


class AttachMessage(BaseModel):
    """
    Payload used by the CLI to send a message into an attached session.

    :param text: The text content of the message to send.
    """
    text: str


def _hub(request: Request) -> AttachedSessionHub:
    """
    Retrieves the AttachedSessionHub instance from the application state.

    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the attached sessions hub is not configured (503).
    :return: The AttachedSessionHub instance.
    """
    hub: Optional[AttachedSessionHub] = getattr(request.app.state, "attached_sessions", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.attached_sessions_not_configured"))
    return hub


def _cli_hub(request: Request) -> AttachedSessionHub:
    """
    Retrieves the AttachedSessionHub instance, restricted only to calls originating from the local CLI device.

    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the request does not originate from the local CLI device (403).
    :return: The AttachedSessionHub instance.
    """
    device = getattr(request.state, "device", None) or {}
    if device.get("device_id") != LOCAL_DEVICE_ID:
        raise HTTPException(status_code=403, detail=_t("error.only_cli_can_attach"))
    return _hub(request)


@router.post("/attached", status_code=201)
async def attach(payload: AttachRequest, request: Request):
    """
    CLI: Registers and attaches to a running agent session.

    :param payload: The request containing session details.
    :param request: The incoming FastAPI request object.
    :return: A dictionary containing the unique attach ID.
    """
    session = _call(_cli_hub(request).register, payload.session_id, payload.cwd, payload.pipeline,
                    payload.model, payload.pid)
    _audit(request, "agent_attach", attach_id=session.attach_id, session_id=session.session_id, cwd=session.cwd)
    return {"attach_id": session.attach_id}


@router.patch("/attached/{attach_id}")
async def attach_update(attach_id: str, payload: AttachUpdate, request: Request):
    """
    CLI: Updates parameters of an already attached session (e.g., switching context or model).

    :param attach_id: The ID of the attachment to update.
    :param payload: The payload containing updated parameters.
    :param request: The incoming FastAPI request object.
    :return: The updated session information.
    """
    session = _call(_cli_hub(request).update, attach_id, payload.session_id, payload.pipeline, payload.model)
    return session.info()


@router.post("/attached/{attach_id}/events")
async def attach_events(attach_id: str, payload: AttachEvents, request: Request):
    """
    CLI: Pushes a batch of events from the web server to the attached CLI session.

    :param attach_id: The ID of the attachment.
    :param payload: The events to push.
    :param request: The incoming FastAPI request object.
    :return: A dictionary containing the last sequence number processed.
    """
    return {"last_seq": _call(_cli_hub(request).push, attach_id, payload.events)}


@router.get("/attached/{attach_id}/inbox")
async def attach_inbox(attach_id: str, request: Request, wait: float = 25):
    """
    CLI: Long-polls the web server for incoming commands directed to the CLI session.

    :param attach_id: The ID of the attachment.
    :param request: The incoming FastAPI request object.
    :param wait: The maximum time to wait for an incoming message.
    :return: A list of incoming messages (e.g., messages, permission requests, cancel signals).
    """
    hub = _cli_hub(request)
    return await asyncio.to_thread(_call, hub.take_inbox, attach_id, wait)


@router.delete("/attached/{attach_id}")
async def detach(attach_id: str, request: Request):
    """
    CLI: Explicitly detaches and closes the session connection from the CLI side.

    :param attach_id: The ID of the attachment to detach.
    :param request: The incoming FastAPI request object.
    :return: A status confirmation dictionary.
    """
    _cli_hub(request).detach(attach_id)
    _audit(request, "agent_detach", attach_id=attach_id)
    return {"status": "ok"}


@router.get("/attached")
async def attached(request: Request):
    """
    Lists all sessions currently attached and managed by this machine's CLI.

    :param request: The incoming FastAPI request object.
    :return: A list of attached session summaries.
    """
    return _hub(request).list()


@router.get("/attached/{attach_id}/events")
async def attached_events(attach_id: str, request: Request, after: int = 0):
    """
    Replays past events or streams new events for an attached session.

    :param attach_id: The ID of the attachment.
    :param request: The incoming FastAPI request object.
    :param after: The sequence number (seq) after which events should start being streamed.
    :return: A StreamingResponse object yielding SSE events.
    """
    session = _call(_hub(request).get, attach_id)
    return StreamingResponse(_stream(session, after), media_type="text/event-stream")


@router.post("/attached/{attach_id}/message")
async def attached_message(attach_id: str, payload: AttachMessage, request: Request):
    """
    Sends a user message into the context of an attached CLI session.

    :param attach_id: The ID of the attachment.
    :param payload: The message content.
    :param request: The incoming FastAPI request object.
    :return: A status confirmation dictionary.
    """
    _call(_hub(request).send_message, attach_id, payload.text)
    _audit(request, "agent_attached_message", attach_id=attach_id)
    return {"status": "sent"}


@router.post("/attached/{attach_id}/permission")
async def attached_permission(attach_id: str, payload: PermissionAnswer, request: Request):
    """
    Answers a permission request originating from an attached CLI session.

    :param attach_id: The ID of the attachment.
    :param payload: The answer containing the decision and optional TOTP.
    :param request: The incoming FastAPI request object.
    :raises HTTPException: If the permission answer fails (e.g., authentication error).
    :return: A status confirmation dictionary.
    """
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
    """
    Interrupts the current turn of an attached CLI session.

    :param attach_id: The ID of the attachment to cancel.
    :param request: The incoming FastAPI request object.
    :return: A status confirmation dictionary.
    """
    _call(_hub(request).cancel, attach_id)
    _audit(request, "agent_attached_cancel", attach_id=attach_id)
    return {"status": "cancelling"}


def _sse(event: dict) -> str:
    """
    Formats a dictionary event into a Server-Sent Event (SSE) string.

    :param event: The event dictionary containing data.
    :return: A string formatted according to SSE protocol.
    """
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"