"""/api/v1/knowledge/*: feed and inspect the agents' knowledge base (component JSON + Markdown docs).

Every route needs a paired device (see routers/auth.py). In relay mode the knowledge lives
here, next to the agents; only inference goes to the Brain Server.
"""

import os
from typing import Any, Dict, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ai.modules.server.routers.auth import require_device
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.knowledge.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/knowledge", dependencies=[Depends(require_device)])


class BuildRequest(BaseModel):
    """
    Defines the parameters for initiating a knowledge base build job.

    Attributes:
        cwd: The project folder (absolute, or relative to the agent workspace).
        mode: The build mode ('missing', 'changed', 'all', or 'diff[:branch]').
        files: A list of specific files to include in the build.
        only: Kinds of content to build ('docs,knowledge' or a list); None builds all.
        source_root: The root directory for source files.
        extensions: List of file extensions to process; None uses last build's, config, or all text files.
        max_files: The maximum number of files to process.
        force: If True, forces a rebuild regardless of changes.
    """
    cwd: Optional[str] = None                # project folder (absolute, or relative to the agent workspace)
    mode: Optional[str] = "changed"          # missing | changed | all | diff[:branch]
    files: Optional[List[str]] = None
    only: Optional[Union[str, List[str]]] = None   # kinds to build: 'docs,knowledge' or a list; None: all
    source_root: Optional[str] = None
    extensions: Optional[List[str]] = None   # None: the last build's, config, or every text file; ["all"]: every text file
    max_files: Optional[int] = None
    force: bool = False


class SourceRequest(BaseModel):
    """
    Defines the parameters for adding a new source to the knowledge base.

    Attributes:
        id: A unique identifier for the source.
        path: The local folder or file path on this machine to load.
        kind: The type of source ('auto', 'knowledge', or 'docs').
        documents: A list of pre-ingested documents, either component JSON objects or {"path", "content"} Markdown.
    """
    id: Optional[str] = None
    path: Optional[str] = None                     # folder/file on this machine
    kind: Optional[str] = "auto"                   # auto | knowledge | docs
    documents: Optional[List[Dict[str, Any]]] = None  # component JSON objects or {"path", "content"} Markdown


def _module(request: Request) -> Any:
    """
    Retrieves the knowledge module instance from the application state.

    Args:
        request: The FastAPI Request object.

    Returns:
        The initialized knowledge module instance.

    Raises:
        HTTPException: If the knowledge module is disabled or not found.
    """
    modules = getattr(request.app.state, "modules", None)
    try:
        module = modules["knowledge"] if modules is not None else None
    except (KeyError, TypeError):
        module = None
    if module is None:
        raise HTTPException(status_code=503, detail=_t("error.knowledge_module_disabled"))
    return module


def _base_dir(request: Request) -> str:
    """
    Determines the base working directory for the server.

    Args:
        request: The FastAPI Request object.

    Returns:
        The absolute path to the configured or current working directory.
    """
    config = getattr(request.app.state, "config", None) or {}
    workdir = config.get("SERVER_AGENT_WORKDIR") if isinstance(config, dict) else None
    return os.path.expanduser(workdir) if workdir else os.getcwd()


@router.get("/sources")
def list_sources(request: Request):
    """
    Lists all currently loaded sources along with their component and document counts.

    Args:
        request: The FastAPI Request object.

    Returns:
        A dictionary containing the list of sources.
    """
    return {"sources": _module(request).get_instance().list_sources()}


@router.post("/sources", status_code=201)
def add_source(request: Request, body: SourceRequest):
    """
    Adds a source to the knowledge base.

    This endpoint supports two modes:
    1. Loading a folder/file from the local machine using `{"path": ...}`.
    2. Ingesting documents directly sent in the request using `{"id": ..., "documents": [...]}`.

    Args:
        request: The FastAPI Request object.
        body: The SourceRequest containing source details.

    Returns:
        A dictionary indicating the success status and summary of the operation.

    Raises:
        HTTPException: If required fields are missing or the source is invalid.
    """
    module = _module(request)
    store = module.get_instance()
    if body.documents is not None:
        if not body.id:
            raise HTTPException(status_code=400, detail=_t("error.id_required_with_documents"))
        summary = store.ingest_documents(body.id, body.documents)
        return {"status": "SUCCESS", **summary}
    if not body.path:
        raise HTTPException(status_code=400, detail=_t("error.path_or_documents_required"))

    from ai.modules.knowledge.sources import parse_source_entry
    spec = parse_source_entry({"id": body.id, "path": body.path, "kind": body.kind}, base_dir=_base_dir(request))
    if spec is None:
        raise HTTPException(status_code=400, detail=_t("error.invalid_source"))
    try:
        summary = store.add_source(spec, reload=True)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {"status": "SUCCESS", **summary}


@router.delete("/sources/{source_id}")
def remove_source(request: Request, source_id: str):
    """
    Removes a source from the knowledge base by its ID.

    Args:
        request: The FastAPI Request object.
        source_id: The ID of the source to remove.

    Returns:
        A dictionary indicating success.

    Raises:
        HTTPException: If the source ID is unknown.
    """
    if not _module(request).get_instance().remove_source(source_id):
        raise HTTPException(status_code=404, detail=_t("error.unknown_source", source_id=source_id))
    return {"status": "SUCCESS"}


@router.get("/search")
def search(request: Request, q: str, top_k: int = 5, source: Optional[List[str]] = None):
    """
    Performs a hybrid search across the entire knowledge base.

    Args:
        request: The FastAPI Request object.
        q: The search query string.
        top_k: The maximum number of results to return (default is 5).
        source: Optional list of specific sources to limit the search to.

    Returns:
        A dictionary containing the query and the list of search results.
    """
    store = _module(request).get_instance()
    return {"query": q, "results": store.search(q, top_k=max(1, min(top_k, 25)), sources=source or None)}


@router.get("/component")
def component(request: Request, path: str):
    """
    Retrieves a specific component's data based on its path.

    Args:
        request: The FastAPI Request object.
        path: The path identifier of the component to retrieve.

    Returns:
        The component data structure.

    Raises:
        HTTPException: If the component is not found.
    """
    card = _module(request).get_instance().get_component(path)
    if not card:
        raise HTTPException(status_code=404, detail=_t("error.component_not_found", path=path))
    return card


# --- building ---------------------------------------------------------------------------

def _builds(request: Request) -> Any:
    """
    Initializes or retrieves the knowledge build service instance from the application state.

    Args:
        request: The FastAPI Request object.

    Returns:
        The KnowledgeBuildService instance.
    """
    builds = getattr(request.app.state, "knowledge_builds", None)
    if builds is None:
        module = _module(request)
        from ai.modules.server.services.knowledge_builds import KnowledgeBuildService
        builds = KnowledgeBuildService(request.app.state.brain_hub, getattr(request.app.state, "agent_service", None), module)
        request.app.state.knowledge_builds = builds
    return builds


def _project(request: Request, cwd: Optional[str]) -> str:
    """
    Resolves the absolute path for a given project context.

    Args:
        request: The FastAPI Request object.
        cwd: The desired current working directory, or None to use the base directory.

    Returns:
        The absolute path of the project.

    Raises:
        HTTPException: If the agent service cannot resolve the CWD.
    """
    from ai.modules.server.services.agent_runs import AgentApiError
    agents = getattr(request.app.state, "agent_service", None)
    try:
        return agents.resolve_cwd(cwd) if agents is not None else os.path.abspath(cwd or _base_dir(request))
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/status")
def build_status(request: Request, cwd: Optional[str] = None):
    """
    Checks the coverage status of a project's generated knowledge (docs + component JSON).

    Args:
        request: The FastAPI Request object.
        cwd: Optional path to the project whose status should be checked.

    Returns:
        The status report for the specified project.
    """
    return _builds(request).status(_project(request, cwd))


@router.post("/build", status_code=202)
def start_build(request: Request, body: BuildRequest):
    """
    Starts a background build job for a project's knowledge using the loaded model.

    Args:
        request: The FastAPI Request object.
        body: The BuildRequest containing build parameters.

    Returns:
        A job information object indicating the build has started.

    Raises:
        HTTPException: If the build parameters are invalid or if the agent service fails.
    """
    from ai.modules.server.services.agent_runs import AgentApiError
    from ai.modules.knowledge.builder import parse_kinds
    project = _project(request, body.cwd)
    try:
        kinds = parse_kinds(body.only)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        job = _builds(request).start(project, mode=body.mode or "changed", files=body.files,
                                     kinds=kinds, source_root=body.source_root,
                                     extensions=body.extensions, max_files=body.max_files, force=body.force)
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return job.info()


@router.get("/build/{job_id}")
def get_build(request: Request, job_id: str):
    """
    Retrieves the status and information for a specific background build job.

    Args:
        request: The FastAPI Request object.
        job_id: The unique ID of the build job.

    Returns:
        The information object for the requested job.

    Raises:
        HTTPException: If the job ID is invalid or the job cannot be found.
    """
    from ai.modules.server.services.agent_runs import AgentApiError
    try:
        return _builds(request).get(job_id).info()
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("/build/{job_id}/cancel")
def cancel_build(request: Request, job_id: str):
    """
    Cancels a running background build job.

    Args:
        request: The FastAPI Request object.
        job_id: The unique ID of the build job to cancel.

    Returns:
        A success status message.

    Raises:
        HTTPException: If the job ID is invalid or the cancellation fails.
    """
    from ai.modules.server.services.agent_runs import AgentApiError
    try:
        _builds(request).cancel(job_id)
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return {"status": "SUCCESS"}


# --- sync between machines (ai knowledge sync HOST) ---------------------------------------

class SyncRead(BaseModel):
    """
    Defines the parameters for reading knowledge files from a remote machine.

    Attributes:
        project: The identifier of the project.
        kind: The type of knowledge to read ('knowledge' or 'docs').
        rels: A list of relative paths/relationships to retrieve.
    """
    project: str
    kind: str
    rels: List[str]


class SyncWrite(BaseModel):
    """
    Defines the parameters for writing knowledge files to a remote machine.

    Attributes:
        project: The identifier of the project.
        kind: The type of knowledge to write ('knowledge' or 'docs').
        files: A list of files (content/metadata) to upload.
        source_root: The root directory used for the build, if this machine never built the project.
        extensions: List of file extensions used during the build.
    """
    project: str
    kind: str
    files: List[Dict[str, Any]]
    source_root: Optional[str] = None      # adopted when this machine never built the project
    extensions: Optional[List[str]] = None


class SyncFinish(BaseModel):
    """
    Defines the parameters for finalizing a knowledge sync operation on the host machine.

    Attributes:
        project: The identifier of the project.
        source_root: The source root used during the build.
        extensions: The file extensions used during the build.
    """
    project: str
    source_root: Optional[str] = None
    extensions: Optional[List[str]] = None


def _sync_service(request: Request) -> Any:
    """
    Initializes and returns the knowledge synchronization service instance.

    Args:
        request: The FastAPI Request object.

    Returns:
        The initialized knowledge service object.
    """
    module = _module(request)
    module.get_instance()          # initializes the module (and its KnowledgeService)
    return module.service


def _sync_project(project: str) -> str:
    """
    Validates and converts a project name into its canonical internal key.

    Args:
        project: The project name string.

    Returns:
        The canonical project key.

    Raises:
        HTTPException: If the project name is not absolute.
    """
    if not project or not os.path.isabs(os.path.expanduser(project)):
        raise HTTPException(status_code=400, detail=_t("error.project_must_be_absolute"))
    from ai.modules.knowledge.registry import project_key
    return project_key(project)


def _sync_call(fn, *args, **kwargs):
    """
    Wraps a synchronization function call to handle specific SyncError exceptions.

    Args:
        fn: The function to call.
        *args: Positional arguments for the function.
        **kwargs: Keyword arguments for the function.

    Returns:
        The result of the function call.

    Raises:
        HTTPException: If the wrapped function raises a SyncError.
    """
    from ai.modules.knowledge.sync import SyncError
    try:
        return fn(*args, **kwargs)
    except SyncError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/sync/projects")
def sync_projects(request: Request):
    """
    Lists all projects that have built knowledge available on this machine,
    including their associated git remote information for cross-machine matching.

    Args:
        request: The FastAPI Request object.

    Returns:
        A dictionary containing the list of known projects.
    """
    from ai.modules.knowledge.sync import list_projects
    return {"projects": list_projects(_sync_service(request))}


@router.get("/sync/state")
def sync_state(request: Request, project: str, source_root: Optional[str] = None,
               extensions: Optional[List[str]] = None):
    """
    Retrieves the build configuration state for a specific project.

    This includes source SHAs and details about generated files, necessary for state synchronization.

    Args:
        request: The FastAPI Request object.
        project: The identifier of the project.
        source_root: Optional source root used during the build.
        extensions: Optional list of file extensions used during the build.

    Returns:
        The synchronization state configuration for the project.
    """
    from ai.modules.knowledge import sync
    service = _sync_service(request)
    cfg = _sync_call(sync.build_config_for, service, _sync_project(project), source_root, extensions)
    return sync.sync_state(cfg)


@router.post("/sync/read")
def sync_read(request: Request, body: SyncRead):
    """
    Reads specific knowledge files from a remote machine based on relationships.

    Args:
        request: The FastAPI Request object.
        body: The SyncRead object specifying the project, kind, and relationships to read.

    Returns:
        A dictionary containing the files retrieved.

    Raises:
        HTTPException: If the synchronization process encounters an error.
    """
    from ai.modules.knowledge import sync
    cfg = _sync_service(request).build_config(_sync_project(body.project))
    return {"files": _sync_call(sync.read_files, cfg, body.kind, body.rels[:sync.BATCH])}


@router.post("/sync/write")
def sync_write(request: Request, body: SyncWrite):
    """
    Writes (uploads) knowledge files to a remote machine.

    Args:
        request: The FastAPI Request object.
        body: The SyncWrite object containing the files and build context.

    Returns:
        A dictionary confirming which files were written.

    Raises:
        HTTPException: If the batch size limit is exceeded or if the synchronization fails.
    """
    from ai.modules.knowledge import sync
    if len(body.files) > sync.BATCH:
        raise HTTPException(status_code=413, detail=_t("error.batch_size_exceeded", BATCH=sync.BATCH))
    cfg = _sync_call(sync.build_config_for, _sync_service(request), _sync_project(body.project),
                     body.source_root, body.extensions)
    return {"written": _sync_call(sync.write_files, cfg, body.kind, body.files)}


@router.post("/sync/delete")
def sync_delete(request: Request, body: SyncRead):
    """
    Removes generated files on the host machine whose source material has been deleted or moved.

    Args:
        request: The FastAPI Request object.
        body: The SyncRead object specifying the project and the list of deleted source paths (rels).

    Returns:
        A dictionary confirming which files were removed.

    Raises:
        HTTPException: If the batch size limit is exceeded or if the synchronization fails.
    """
    from ai.modules.knowledge import sync
    if len(body.rels) > sync.BATCH:
        raise HTTPException(status_code=413, detail=_t("error.batch_size_exceeded", BATCH=sync.BATCH))
    cfg = _sync_service(request).build_config(_sync_project(body.project))
    return {"removed": _sync_call(sync.delete_files, cfg, body.kind, body.rels)}


@router.post("/sync/finish")
def sync_finish(request: Request, body: SyncFinish):
    """
    Finalizes a knowledge synchronization push by registering and reloading the project's knowledge on the host.

    Args:
        request: The FastAPI Request object.
        body: The SyncFinish object containing the project context (source_root, extensions).

    Returns:
        A dictionary containing the export status.

    Raises:
        HTTPException: If the synchronization or finalization fails.
    """
    from ai.modules.knowledge import sync
    service = _sync_service(request)
    cfg = _sync_call(sync.build_config_for, service, _sync_project(body.project), body.source_root, body.extensions)
    return {"export": sync.finish(service, cfg)}