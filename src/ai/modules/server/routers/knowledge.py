"""
/api/v1/knowledge/*: feed and inspect the agents' knowledge base (component JSON + Markdown docs).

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
    return LocaleService.get_instance().get(f"modules.server.routers.knowledge.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/knowledge", dependencies=[Depends(require_device)])


class BuildRequest(BaseModel):
    cwd: Optional[str] = None                # project folder (absolute, or relative to the agent workspace)
    mode: Optional[str] = "changed"          # missing | changed | all | diff[:branch]
    files: Optional[List[str]] = None
    only: Optional[Union[str, List[str]]] = None   # kinds to build: 'docs,knowledge' or a list; None: all
    source_root: Optional[str] = None
    extensions: Optional[List[str]] = None   # None: the last build's, config, or every text file; ["all"]: every text file
    max_files: Optional[int] = None
    force: bool = False


class SourceRequest(BaseModel):
    id: Optional[str] = None
    path: Optional[str] = None                     # folder/file on this machine
    kind: Optional[str] = "auto"                   # auto | knowledge | docs
    documents: Optional[List[Dict[str, Any]]] = None  # component JSON objects or {"path", "content"} Markdown


def _module(request: Request):
    modules = getattr(request.app.state, "modules", None)
    try:
        module = modules["knowledge"] if modules is not None else None
    except (KeyError, TypeError):
        module = None
    if module is None:
        raise HTTPException(status_code=503, detail=_t("error.knowledge_module_disabled"))
    return module


def _base_dir(request: Request) -> str:
    config = getattr(request.app.state, "config", None) or {}
    workdir = config.get("SERVER_AGENT_WORKDIR") if isinstance(config, dict) else None
    return os.path.expanduser(workdir) if workdir else os.getcwd()


@router.get("/sources")
def list_sources(request: Request):
    """Loaded sources with their component/doc counts."""
    return {"sources": _module(request).get_instance().list_sources()}


@router.post("/sources", status_code=201)
def add_source(request: Request, body: SourceRequest):
    """
    Adds a source: ``{"path": ...}`` loads a folder on this machine (relative to the agent
    workdir); ``{"id": ..., "documents": [...]}`` ingests documents sent in the request.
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
    if not _module(request).get_instance().remove_source(source_id):
        raise HTTPException(status_code=404, detail=_t("error.unknown_source", source_id=source_id))
    return {"status": "SUCCESS"}


@router.get("/search")
def search(request: Request, q: str, top_k: int = 5, source: Optional[List[str]] = None):
    """Hybrid search over the knowledge base (what agents get from search_knowledge)."""
    store = _module(request).get_instance()
    return {"query": q, "results": store.search(q, top_k=max(1, min(top_k, 25)), sources=source or None)}


@router.get("/component")
def component(request: Request, path: str):
    card = _module(request).get_instance().get_component(path)
    if not card:
        raise HTTPException(status_code=404, detail=_t("error.component_not_found", path=path))
    return card


# --- building ---------------------------------------------------------------------------

def _builds(request: Request):
    builds = getattr(request.app.state, "knowledge_builds", None)
    if builds is None:
        module = _module(request)
        from ai.modules.server.services.knowledge_builds import KnowledgeBuildService
        builds = KnowledgeBuildService(request.app.state.brain_hub, getattr(request.app.state, "agent_service", None), module)
        request.app.state.knowledge_builds = builds
    return builds


def _project(request: Request, cwd: Optional[str]) -> str:
    from ai.modules.server.services.agent_runs import AgentApiError
    agents = getattr(request.app.state, "agent_service", None)
    try:
        return agents.resolve_cwd(cwd) if agents is not None else os.path.abspath(cwd or _base_dir(request))
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/status")
def build_status(request: Request, cwd: Optional[str] = None):
    """Coverage of a project's generated knowledge (docs + component JSON)."""
    return _builds(request).status(_project(request, cwd))


@router.post("/build", status_code=202)
def start_build(request: Request, body: BuildRequest):
    """Starts a background build of a project's knowledge with the loaded model."""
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
    from ai.modules.server.services.agent_runs import AgentApiError
    try:
        return _builds(request).get(job_id).info()
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("/build/{job_id}/cancel")
def cancel_build(request: Request, job_id: str):
    from ai.modules.server.services.agent_runs import AgentApiError
    try:
        _builds(request).cancel(job_id)
    except AgentApiError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)
    return {"status": "SUCCESS"}


# --- sync between machines (ai knowledge sync HOST) ---------------------------------------

class SyncRead(BaseModel):
    project: str
    kind: str
    rels: List[str]


class SyncWrite(BaseModel):
    project: str
    kind: str
    files: List[Dict[str, Any]]
    source_root: Optional[str] = None      # adopted when this machine never built the project
    extensions: Optional[List[str]] = None


class SyncFinish(BaseModel):
    project: str
    source_root: Optional[str] = None
    extensions: Optional[List[str]] = None


def _sync_service(request: Request):
    module = _module(request)
    module.get_instance()          # initializes the module (and its KnowledgeService)
    return module.service


def _sync_project(project: str) -> str:
    if not project or not os.path.isabs(os.path.expanduser(project)):
        raise HTTPException(status_code=400, detail=_t("error.project_must_be_absolute"))
    from ai.modules.knowledge.registry import project_key
    return project_key(project)


def _sync_call(fn, *args, **kwargs):
    from ai.modules.knowledge.sync import SyncError
    try:
        return fn(*args, **kwargs)
    except SyncError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/sync/projects")
def sync_projects(request: Request):
    """Projects with built knowledge here, with their git remote (to match them across machines)."""
    from ai.modules.knowledge.sync import list_projects
    return {"projects": list_projects(_sync_service(request))}


@router.get("/sync/state")
def sync_state(request: Request, project: str, source_root: Optional[str] = None,
               extensions: Optional[List[str]] = None):
    """A project's source shas and generated files (see modules/knowledge/sync.py)."""
    from ai.modules.knowledge import sync
    service = _sync_service(request)
    cfg = _sync_call(sync.build_config_for, service, _sync_project(project), source_root, extensions)
    return sync.sync_state(cfg)


@router.post("/sync/read")
def sync_read(request: Request, body: SyncRead):
    from ai.modules.knowledge import sync
    cfg = _sync_service(request).build_config(_sync_project(body.project))
    return {"files": _sync_call(sync.read_files, cfg, body.kind, body.rels[:sync.BATCH])}


@router.post("/sync/write")
def sync_write(request: Request, body: SyncWrite):
    from ai.modules.knowledge import sync
    if len(body.files) > sync.BATCH:
        raise HTTPException(status_code=413, detail=_t("error.batch_size_exceeded", BATCH=sync.BATCH))
    cfg = _sync_call(sync.build_config_for, _sync_service(request), _sync_project(body.project),
                     body.source_root, body.extensions)
    return {"written": _sync_call(sync.write_files, cfg, body.kind, body.files)}


@router.post("/sync/delete")
def sync_delete(request: Request, body: SyncRead):
    """Removes generated files whose source was deleted or moved (``rels``: source paths)."""
    from ai.modules.knowledge import sync
    if len(body.rels) > sync.BATCH:
        raise HTTPException(status_code=413, detail=_t("error.batch_size_exceeded", BATCH=sync.BATCH))
    cfg = _sync_service(request).build_config(_sync_project(body.project))
    return {"removed": _sync_call(sync.delete_files, cfg, body.kind, body.rels)}


@router.post("/sync/finish")
def sync_finish(request: Request, body: SyncFinish):
    """After a push: register and reload the project's knowledge here."""
    from ai.modules.knowledge import sync
    service = _sync_service(request)
    cfg = _sync_call(sync.build_config_for, service, _sync_project(body.project), body.source_root, body.extensions)
    return {"export": sync.finish(service, cfg)}
