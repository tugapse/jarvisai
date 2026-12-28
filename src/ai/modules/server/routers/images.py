"""
Image generation (OpenAI-style), served by the Brain Server's image models (``model_type`` sd_cpp).

  POST /api/v1/images/generations   {prompt, model?, n?, size? | width?/height?, steps?, cfg_scale?,
                                     seed?, negative_prompt?, sample_method?, raw_prompt?,
                                     ref_images?: [base64 | asset:<id>], vae_tiling?, on_busy?,
                                     client?}
                                    -> {created, model, data: [{b64_json, seed}], width, height,
                                        steps, timings: {load_s, generate_s}}
  GET  /api/v1/images/models        the image model configs

Open like chat completions (trusted networks only). The image model takes the GPU from the LLM
(see BrainHub.generate_image). A relay server forwards both routes to its Brain Server, so a
machine without a GPU never loads an image model.
"""

import asyncio
import time
from typing import List, Optional, Union

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.routers.images.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/images")

RELAYED_HEADER = "x-jarvis-relayed"
RELAY_TIMEOUT = 1800.0  # seconds: the first request downloads and loads the model


class ImageRequest(BaseModel):
    prompt: str
    model: Optional[str] = None
    n: Optional[int] = None
    size: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    steps: Optional[int] = None
    cfg_scale: Optional[float] = None
    seed: Optional[int] = None
    negative_prompt: Optional[str] = None
    sample_method: Optional[str] = None
    raw_prompt: Optional[bool] = None       # skip the model's prompt_template
    ref_images: Optional[List[str]] = None  # base64 PNG/JPEG/WebP or asset:<id>: references (character, style, edit source)
    vae_tiling: Optional[Union[bool, str]] = None  # true | false | "auto" (default: tiles when VRAM is short)
    response_format: Optional[str] = None  # only b64_json
    on_busy: Optional[str] = None          # wait (default) | fail | force
    client: Optional[str] = None           # who the image is for, shown in the activity line


def _hub(request: Request):
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.no_model_hub"))
    return hub


def _relay(hub, request: Request, method: str, path: str, body: Optional[dict] = None):
    """Sends the request to the Brain Server; its HTTP errors come back as they are."""
    import httpx
    if request.headers.get(RELAYED_HEADER):
        # A relay pointing at another relay (or at itself) would forward forever.
        raise HTTPException(status_code=508, detail=_t("error.request_relayed_twice"))
    try:
        from ai.services.locale_service import language_headers
        response = httpx.request(method, f"{hub.relay_url}{path}", json=body, timeout=RELAY_TIMEOUT,
                                 headers={RELAYED_HEADER: "1", **language_headers()})
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=_t("error.brain_server_timeout", relay_url=hub.relay_url, e=e))
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = response.text
        # Name the Brain Server: its "on this server" would otherwise read as this relay.
        raise HTTPException(status_code=response.status_code,
                            detail=_t("error.brain_server_error", relay_url=hub.relay_url, detail=detail or f'HTTP {response.status_code}'))
    return response.json()


@router.get("/models")
async def image_models(request: Request):
    """``[{key, model_name, model_type, ...}]``: the image model configs (the Brain Server's on a relay)."""
    hub = _hub(request)
    if hub.relay_url:
        return await asyncio.to_thread(_relay, hub, request, "GET", "/api/v1/images/models")
    from ai.modules.images.images_module import is_images_installed
    if not is_images_installed():
        return []
    from ai.modules.images.image_config import DEFAULT_IMAGE_MODEL
    models = await asyncio.to_thread(hub.list_image_models)
    for entry in models:
        entry["default"] = entry["key"] == DEFAULT_IMAGE_MODEL
    return models


@router.post("/generations")
async def generate(payload: ImageRequest, request: Request):
    hub = _hub(request)
    body = payload.model_dump(exclude_none=True)
    if payload.response_format not in (None, "b64_json"):
        raise HTTPException(status_code=400, detail=_t("error.unsupported_response_format"))
    if hub.relay_url:
        body.setdefault("client", request.client.host if request.client else "")
        return await asyncio.to_thread(_relay, hub, request, "POST", "/api/v1/images/generations", body)

    from ai.modules.images.image_config import ImageConfigError
    from ai.modules.images.sd_cpp_engine import ImageEngineError
    from ai.modules.server.brain_hub import ON_BUSY_POLICIES, ON_BUSY_WAIT
    from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError

    on_busy = payload.on_busy or ON_BUSY_WAIT
    if on_busy not in ON_BUSY_POLICIES:
        raise HTTPException(status_code=400, detail=_t("error.invalid_on_busy_policy", ON_BUSY_POLICIES=', '.join(ON_BUSY_POLICIES)))
    client = payload.client or (request.client.host if request.client else "")
    if body.get("ref_images"):
        from ai.modules.server.routers.studio import _errors, _services
        body["ref_images"] = _errors(_services(request)[0].resolve_refs, body["ref_images"])
    try:
        result = await asyncio.to_thread(hub.generate_image, payload.model, body, on_busy, _t("status.activity_line", client=client))
    except ImageConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ModelNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ModelBusyError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except (ModelLoadError, ImageEngineError) as e:
        func.error(_t("error.generation_failed", e=e))
        raise HTTPException(status_code=500, detail=str(e))
    return {
        "created": int(time.time()),
        "model": result["model"],
        "data": [{"b64_json": image["png_b64"], "seed": image["seed"]} for image in result["images"]],
        "width": result["width"],
        "height": result["height"],
        "steps": result["steps"],
        "vae_tiling": result.get("vae_tiling", False),
        "timings": {"load_s": result["load_s"], "generate_s": result["generate_s"]},
    }
