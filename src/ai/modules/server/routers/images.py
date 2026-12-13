"""Image generation (OpenAI-style), served by the Brain Server's image models (``model_type`` sd_cpp).

  POST /api/v1/images/generations   {prompt, model?, n?, size? | width?/height?, steps?, cfg_scale?,
                                     seed?, negative_prompt?, sample_method?, raw_prompt?,
                                     ref_images?: [base64], vae_tiling?, on_busy?, client?}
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
    """
    Translates a given key using the LocaleService.

    :param key: The translation key.
    :param kwargs: Keyword arguments to pass to the translation function.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.images.{key}", **kwargs)


router = APIRouter(prefix="/api/v1/images")

RELAYED_HEADER = "x-jarvis-relayed"
RELAY_TIMEOUT = 1800.0  # seconds: the first request downloads and loads the model


class ImageRequest(BaseModel):
    """
    Defines the structure for an image generation request payload.
    """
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
    ref_images: Optional[List[str]] = None  # base64 PNG/JPEG/WebP: references (character, style, edit source)
    vae_tiling: Optional[Union[bool, str]] = None  # true | false | "auto" (default: tiles when VRAM is short)
    response_format: Optional[str] = None  # only b64_json
    on_busy: Optional[str] = None          # wait (default) | fail | force
    client: Optional[str] = None           # who the image is for, shown in the activity line


def _hub(request: Request) -> object:
    """
    Retrieves the BrainHub instance from the request state.

    :param request: The incoming FastAPI Request object.
    :raises HTTPException: If the BrainHub is not available in the request state.
    :return: The BrainHub instance.
    """
    hub = getattr(request.app.state, "brain_hub", None)
    if hub is None:
        raise HTTPException(status_code=503, detail=_t("error.no_model_hub"))
    return hub


def _relay(hub: object, request: Request, method: str, path: str, body: Optional[dict] = None) -> dict:
    """
    Forwards the request to the Brain Server via the hub's relay URL.

    :param hub: The BrainHub instance containing the relay URL.
    :param request: The incoming FastAPI Request object.
    :param method: The HTTP method (e.g., "GET", "POST").
    :param path: The target path on the Brain Server.
    :param body: The JSON body of the request, if applicable.
    :raises HTTPException: If relaying fails due to double relaying, timeout, or server errors.
    :return: The JSON response from the Brain Server.
    """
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
async def image_models(request: Request) -> List[dict]:
    """
    Retrieves the configurations for available image models.

    If the server is acting as a relay, it forwards the request to the Brain Server.
    Otherwise, it lists models directly from the local hub.

    :param request: The incoming FastAPI Request object.
    :return: A list of dictionaries, each describing an image model configuration.
    """
    hub = _hub(request)
    if hub.relay_url:
        return await asyncio.to_thread(_relay, hub, request, "GET", "/api/v1/images/models")
    from ai.core.images.image_config import DEFAULT_IMAGE_MODEL
    models = await asyncio.to_thread(hub.list_image_models)
    for entry in models:
        entry["default"] = entry["key"] == DEFAULT_IMAGE_MODEL
    return models


@router.post("/generations")
async def generate(payload: ImageRequest, request: Request) -> dict:
    """
    Generates an image based on the provided prompt and configuration.

    If the server is acting as a relay, it forwards the request to the Brain Server.
    Otherwise, it executes the generation locally using the BrainHub.

    :param payload: The ImageRequest object containing generation parameters.
    :param request: The incoming FastAPI Request object, used to determine client identity.
    :raises HTTPException: If the request is invalid, the model is not found, or generation fails.
    :return: A dictionary containing the generated image data, metadata, and timings.
    """
    hub = _hub(request)
    body = payload.model_dump(exclude_none=True)
    if payload.response_format not in (None, "b64_json"):
        raise HTTPException(status_code=400, detail=_t("error.unsupported_response_format"))
    if hub.relay_url:
        body.setdefault("client", request.client.host if request.client else "")
        return await asyncio.to_thread(_relay, hub, request, "POST", "/api/v1/images/generations", body)

    from ai.core.images.image_config import ImageConfigError
    from ai.core.images.sd_cpp_engine import ImageEngineError
    from ai.modules.server.brain_hub import ON_BUSY_POLICIES, ON_BUSY_WAIT
    from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError

    on_busy = payload.on_busy or ON_BUSY_WAIT
    if on_busy not in ON_BUSY_POLICIES:
        raise HTTPException(status_code=400, detail=_t("error.invalid_on_busy_policy", ON_BUSY_POLICIES=', '.join(ON_BUSY_POLICIES)))
    client = payload.client or (request.client.host if request.client else "")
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