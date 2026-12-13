from fastapi import APIRouter, Depends, HTTPException, Request

from ai.modules.server.routers.auth import require_device
from typing import Optional

from ai.modules.server.schemas import UpdateSessionRequest
from ai.modules.server.services.session_manager import (
    InvalidPathError as SessionInvalidPathError,
    SessionNotFoundError,
)
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key using the LocaleService.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to pass to the translation function.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.sessions.{key}", **kwargs)


router = APIRouter()

@router.get("/api/v1/sessions")
async def get_sessions(request: Request, session_folder: Optional[str] = None):
    """
    Retrieve a list of saved sessions. Optionally filter by a sub-folder.

    :param request: The FastAPI Request object.
    :param session_folder: Optional path to filter sessions by sub-folder.
    :raises HTTPException: If the session manager is not configured (500) or if loading fails (500).
    :return: A dictionary containing the list of sessions.
    """
    session_manager = request.app.state.session_manager
    if session_manager is None:
        raise HTTPException(
            status_code=500, detail=_t("error.session_manager_not_configured")
        )
    from ai.modules.server.services.client_access import viewer as _viewer
    try:
        sessions = session_manager.list_sessions(session_folder)
        who = _viewer(request)
        # Paired devices see every session; an unpaired browser only the ones it created.
        visible = [s for s in sessions if who.can_see(s.get("owner"))]
        return {"sessions": [{k: v for k, v in s.items() if k != "owner"} for s in visible]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=_t("error.failed_to_load_sessions", e=e))

@router.get("/api/v1/sessions/{session_path:path}")
async def get_session_content(request: Request, session_path: str):
    """
    Retrieve the content of a specific saved session identified by its path.

    :param request: The FastAPI Request object.
    :param session_path: The full path to the session file.
    :raises HTTPException: If the session is not found (404), the path is invalid (400), or if loading fails (500).
    :return: The content of the session.
    """
    session_manager = request.app.state.session_manager
    if session_manager is None:
        raise HTTPException(
            status_code=500, detail=_t("error.session_manager_not_configured")
        )
    from ai.modules.server.services.client_access import viewer as _viewer
    try:
        content = session_manager.load_session(session_path)
        if not _viewer(request).can_see(content.get("owner")):
            raise SessionNotFoundError(session_path)   # same answer as a missing session
        content.pop("owner", None)
        return content
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail=_t("error.session_not_found"))
    except SessionInvalidPathError:
        raise HTTPException(status_code=400, detail=_t("error.invalid_path"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=_t("error.failed_to_load_session", e=e))

# The /title route is declared first: the catch-all {session_path:path} would swallow it.
@router.put("/api/v1/sessions/{session_path:path}/title", dependencies=[Depends(require_device)])
async def update_session_title(
    request: Request, session_path: str, payload: UpdateSessionRequest
):
    """
    Update only the session title for a specified session path.

    :param request: The FastAPI Request object.
    :param session_path: The path of the session to update.
    :param payload: The request body containing the new session title.
    :raises HTTPException: If the session manager is not configured (500), title is missing (400), or if the update fails (404, 400, 500).
    :return: The result returned by the session manager upon successful title update.
    """
    session_manager = request.app.state.session_manager
    if session_manager is None:
        raise HTTPException(
            status_code=500, detail=_t("error.session_manager_not_configured")
        )

    title = getattr(payload, "session_title", None)
    if title is None:
        raise HTTPException(
            status_code=400, detail=_t("error.missing_session_title")
        )

    try:
        result = session_manager.update_session_title(session_path, title)
        return result
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SessionInvalidPathError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=_t("error.failed_to_update_session_title", e=e)
        )

@router.put("/api/v1/sessions/{session_path:path}", dependencies=[Depends(require_device)])
async def update_session_content(
    request: Request, session_path: str, payload: UpdateSessionRequest
):
    """
    Overwrite the entire session content for a specified session path.

    Expects payload.session_content to be provided.

    :param request: The FastAPI Request object.
    :param session_path: The path of the session to update.
    :param payload: The request body containing the new session content.
    :raises HTTPException: If the session manager is not configured (500), content is missing (400), or if the update fails (404, 400, 500).
    :return: A success message upon successful update.
    """
    session_manager = request.app.state.session_manager
    if session_manager is None:
        raise HTTPException(
            status_code=500, detail=_t("error.session_manager_not_configured")
        )

    content = getattr(payload, "session_content", None)
    if content is None:
        raise HTTPException(
            status_code=400, detail=_t("error.missing_session_content")
        )

    if isinstance(content, list):
        content = [m.model_dump() if hasattr(m, "model_dump") else m for m in content]
        if not all(isinstance(m, dict) and "role" in m and "content" in m for m in content):
            raise HTTPException(status_code=400, detail=_t("error.invalid_message_format"))
    elif not isinstance(content, dict) or not isinstance(content.get("messages"), list):
        raise HTTPException(
            status_code=400,
            detail=_t("error.invalid_session_content_structure"))
    elif payload.session_title is not None:
        content = {**content, "session_title": payload.session_title}

    try:
        session_manager.update_session_content(session_path, content)
        return {"message": _t("status.session_content_updated_successfully")}
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SessionInvalidPathError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=_t("error.failed_to_update_session", e=e)
        )

@router.delete("/api/v1/sessions/{session_path:path}", dependencies=[Depends(require_device)])
async def delete_session(request: Request, session_path: str):
    """
    Delete a specific session file identified by its path.

    :param request: The FastAPI Request object.
    :param session_path: The path of the session to delete.
    :raises HTTPException: If the session manager is not configured (500), the session is not found (404), the path is invalid (400), or if deletion fails (500).
    :return: A success status message upon successful deletion.
    """
    session_manager = request.app.state.session_manager
    if session_manager is None:
        raise HTTPException(
            status_code=500, detail=_t("error.session_manager_not_configured")
        )

    try:
        session_manager.delete_session(session_path)
        return {"status": "success", "message": _t("status.session_deleted", session_path=session_path)}
    except SessionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SessionInvalidPathError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=_t("error.failed_to_delete_session", e=e)
        )