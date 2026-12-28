"""
The Studio: images drawn as background jobs and kept as assets on the Brain Server.

  POST   /api/v1/studio/jobs                 {kind: image, prompt, ...} -> 202 job
  GET    /api/v1/studio/jobs                 recent jobs, newest first
  GET    /api/v1/studio/jobs/{id}            {id, kind, status, progress, error, asset_id, ...}
  POST   /api/v1/studio/jobs/{id}/cancel
  GET    /api/v1/studio/assets?kind=&limit=  assets, newest first
  POST   /api/v1/studio/assets               {image: base64 | data URL, name?} -> an upload asset
  GET    /api/v1/studio/assets/{id}          its meta (files, prompt, model, seed, params, summary)
  GET    /api/v1/studio/assets/{id}/files/{name}
  GET    /api/v1/studio/assets/{id}/image    its main image, for thumbnails
  DELETE /api/v1/studio/assets/{id}

Image job fields are those of ``/api/v1/images/generations``; ``ref_images`` accepts ``asset:<id>``.
Open like the image API (trusted networks); a relay forwards every route to its Brain Server, which
keeps the only gallery.
"""

import asyncio
import os
from typing import List, Optional, Union

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from ai.modules.server.routers.images import RELAYED_HEADER, RELAY_TIMEOUT, _hub, _relay
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.routers.studio.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/studio")


class StudioJobRequest(BaseModel):
    kind: str = "image"
    prompt: str = ""
    model: Optional[str] = None
    seed: Optional[int] = None
    steps: Optional[int] = None
    on_busy: Optional[str] = None
    n: Optional[int] = None
    size: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    cfg_scale: Optional[float] = None
    negative_prompt: Optional[str] = None
    sample_method: Optional[str] = None
    raw_prompt: Optional[bool] = None
    ref_images: Optional[List[str]] = None
    vae_tiling: Optional[Union[bool, str]] = None
    textured: Optional[bool] = None
    max_faces: Optional[int] = None
    octree_resolution: Optional[int] = None
    remove_bg: Optional[bool] = None
    guidance_scale: Optional[float] = None
    client: Optional[str] = None


class UploadRequest(BaseModel):
    image: str
    name: Optional[str] = None


def _services(request: Request):
    """The Brain Server's (store, jobs), made on first use."""
    state = request.app.state
    if getattr(state, "studio_jobs", None) is None:
        from ai.modules.server.services.studio_jobs import StudioJobs
        from ai.modules.server.services.studio_store import StudioStore
        from ai.services.directory_manager import DirectoryManager
        store = getattr(state, "studio_store", None) or StudioStore(
            os.path.join(DirectoryManager().get_user_directory(), "studio"))
        state.studio_store = store
        state.studio_jobs = StudioJobs(_hub(request), store)
    return state.studio_store, state.studio_jobs


def _relay_url(request: Request) -> Optional[str]:
    return getattr(_hub(request), "relay_url", None)


async def _forward(request: Request, method: str, path: str, body: Optional[dict] = None):
    hub = _hub(request)
    query = f"?{request.url.query}" if request.url.query else ""
    return await asyncio.to_thread(_relay, hub, request, method, path + query, body)


def _errors(call, *args, **kwargs):
    from ai.modules.server.services.studio_jobs import JobNotFound
    from ai.modules.server.services.studio_store import AssetNotFound, StudioError
    try:
        return call(*args, **kwargs)
    except (JobNotFound, AssetNotFound) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except (StudioError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- jobs ----------------------------------------------------------------------------------------

@router.post("/jobs", status_code=202)
async def start_job(payload: StudioJobRequest, request: Request):
    body = payload.model_dump(exclude_none=True)
    if _relay_url(request):
        body.setdefault("client", request.client.host if request.client else "")
        return await _forward(request, "POST", "/api/v1/studio/jobs", body)
    _store, jobs = _services(request)
    kind = body.pop("kind")
    client = body.pop("client", None) or (request.client.host if request.client else "")
    _errors(jobs.check, kind, body)
    return jobs.submit(kind, body, client).to_dict()


@router.get("/jobs")
async def list_jobs(request: Request):
    if _relay_url(request):
        return await _forward(request, "GET", "/api/v1/studio/jobs")
    return [job.to_dict() for job in _services(request)[1].list()]


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, request: Request):
    if _relay_url(request):
        return await _forward(request, "GET", f"/api/v1/studio/jobs/{job_id}")
    return _errors(_services(request)[1].get, job_id).to_dict()


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, request: Request):
    if _relay_url(request):
        return await _forward(request, "POST", f"/api/v1/studio/jobs/{job_id}/cancel", {})
    return _errors(_services(request)[1].cancel, job_id).to_dict()


@router.get("/3d/models")
async def list_3d_models_route(request: Request):
    if _relay_url(request):
        return await _forward(request, "GET", "/api/v1/studio/3d/models")
    from ai.modules.mesh3d import is_mesh3d_installed, list_3d_models
    if not is_mesh3d_installed():
        return []
    return list_3d_models()


# --- assets --------------------------------------------------------------------------------------

@router.get("/assets")
async def list_assets(request: Request, kind: Optional[str] = None, limit: int = 0):
    if _relay_url(request):
        return await _forward(request, "GET", "/api/v1/studio/assets")
    return await asyncio.to_thread(_services(request)[0].list, kind, max(0, limit))


@router.post("/assets", status_code=201)
async def upload_asset(payload: UploadRequest, request: Request):
    if _relay_url(request):
        return await _forward(request, "POST", "/api/v1/studio/assets", payload.model_dump(exclude_none=True))
    return _errors(_services(request)[0].upload, payload.image, payload.name or "")


@router.get("/assets/{asset_id}")
async def get_asset(asset_id: str, request: Request):
    if _relay_url(request):
        return await _forward(request, "GET", f"/api/v1/studio/assets/{asset_id}")
    return _errors(_services(request)[0].get, asset_id)


@router.delete("/assets/{asset_id}")
async def delete_asset(asset_id: str, request: Request):
    if _relay_url(request):
        return await _forward(request, "DELETE", f"/api/v1/studio/assets/{asset_id}")
    _errors(_services(request)[0].delete, asset_id)
    return {"deleted": asset_id}


@router.get("/assets/{asset_id}/image")
async def asset_image(asset_id: str, request: Request):
    hub = _hub(request)
    if hub.relay_url:
        return await asyncio.to_thread(_relay_bytes, hub, request, f"/api/v1/studio/assets/{asset_id}/image")
    store = _services(request)[0]
    record = _errors(store.get, asset_id)
    path = _errors(store.file_path, asset_id, record.get("preview") or record["main"])
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/assets/{asset_id}/files/{name:path}")
async def asset_file(asset_id: str, name: str, request: Request):
    hub = _hub(request)
    if hub.relay_url:
        return await asyncio.to_thread(_relay_bytes, hub, request, f"/api/v1/studio/assets/{asset_id}/files/{name}")
    path = _errors(_services(request)[0].file_path, asset_id, name)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/assets/{asset_id}/export")
async def export_asset(asset_id: str, request: Request, format: str = "glb"):
    hub = _hub(request)
    if hub.relay_url:
        return await asyncio.to_thread(
            _relay_bytes, hub, request, f"/api/v1/studio/assets/{asset_id}/export?format={format}"
        )
    from ai.modules.mesh3d import Mesh3DError, export_mesh3d_file, is_mesh3d_installed, normalize_export_format

    store = _services(request)[0]
    record = _errors(store.get, asset_id)
    if record.get("kind") != "model3d":
        raise HTTPException(status_code=400, detail="Only 3D model assets can be exported to 3D formats.")
    try:
        norm = normalize_export_format(format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if norm != "glb" and not is_mesh3d_installed():
        raise HTTPException(status_code=400, detail="3D engine is not installed. Run 'ai install' to enable 3D export.")
    glb_path = _errors(store.file_path, asset_id, record["main"])
    stem = os.path.splitext(record["main"])[0]
    try:
        data, filename, media_type = await asyncio.to_thread(export_mesh3d_file, glb_path, norm, stem)
    except Mesh3DError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache",
        },
    )


def _relay_bytes(hub, request: Request, path: str) -> Response:
    """A file from the Brain Server, passed on as it is."""
    import httpx
    if request.headers.get(RELAYED_HEADER):
        raise HTTPException(status_code=508, detail=_t("error.request_relayed_twice"))
    try:
        response = httpx.get(f"{hub.relay_url}{path}", timeout=RELAY_TIMEOUT, headers={RELAYED_HEADER: "1"})
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=_t("error.brain_server_timeout", relay_url=hub.relay_url, e=e))
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text or f"HTTP {response.status_code}")
    headers = {"Cache-Control": response.headers.get("cache-control", "no-cache")}
    disposition = response.headers.get("content-disposition")
    if disposition:
        headers["Content-Disposition"] = disposition
    return Response(content=response.content, media_type=response.headers.get("content-type"), headers=headers)
