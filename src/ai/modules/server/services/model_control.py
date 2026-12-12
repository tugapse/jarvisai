"""
Unloading chat models for the HTTP API: ``POST /api/v1/model/unload`` (``ai models unload``) and
``POST /api/v1/brain/unload`` (the web System page). Both free one loaded model or all of them,
and refuse while what they would free is in use.
"""

from typing import Any, Dict, Optional

from fastapi import HTTPException

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.model_control.{key}", **kwargs)


def unload(hub: Any, agent_service: Any = None, model: Optional[str] = None) -> Dict[str, Any]:
    """
    Frees ``model`` (a loaded config key), or every loaded model when it is empty. Blocking: run
    it off the event loop (unloading joins the generation thread and frees memory).

    Returns:
        ``{"status": "unloaded", "model": <what was unloaded, or null>, "models": <still loaded>}``.

    Raises:
        HTTPException: 404 ``model`` is not loaded; 409 what would be freed is in use.
    """
    if model and model.strip():
        key = hub.model_key(model)
        image_key = getattr(getattr(hub, "image_engine", None), "key", None)
        if key not in hub.loaded_models() and key != image_key:
            loaded = ", ".join(hub.loaded_models()) or "none"
            raise HTTPException(status_code=404, detail=_t("error.model_not_loaded", model=key, loaded=loaded))
        if hub.model_busy(key) or (key == image_key and hub.busy):
            raise HTTPException(status_code=409, detail=_t("error.model_in_use", usage=hub.describe_usage(key)))
        unloaded = hub.unload_brain(key)
    else:
        if agent_service is not None and getattr(agent_service, "busy", False):
            raise HTTPException(status_code=409, detail=_t("error.agent_run_in_progress"))
        if hub.busy:
            raise HTTPException(status_code=409, detail=_t("error.model_in_use", usage=hub.describe_usage()))
        unloaded = hub.unload_brain()
    return {"status": "unloaded", "model": unloaded, "models": hub.loaded_models()}
