from pathlib import Path
import json
import asyncio
import contextvars
from urllib.parse import urlparse
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from typing import Any, Dict, Optional

import ai.functions as func  # reuse your logging utilities

from ai.modules.server.schemas import (
    ChatCompletionRequest,
    LoadModelRequest,
    UnloadModelRequest,
    UpdateSessionRequest,
    PromptCreateRequest,
    PromptUpdateRequest,
)
from ai.modules.server.middleware import MIMETypeFixerMiddleware, RequestLocaleMiddleware
from ai.modules.server.services.session_manager import (
    InvalidPathError as SessionInvalidPathError,
    SessionManager,
    SessionNotFoundError,
)
from ai.modules.server.services.prompt_manager import (
    InvalidPathError as PromptInvalidPathError,
    PromptManager,
    PromptNotFoundError,
    PromptAccessError,
)
from ai.modules.server.services.chat import ChatService
from ai.modules.server.brain_hub import BrainHub
from ai.modules.server.services.frontend import API_LEVEL
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key using the LocaleService instance.

    Args:
        key: The localization key string.
        **kwargs: Keyword arguments to substitute into the translation string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.app.{key}", **kwargs)


def create_app(brain_hub: BrainHub, config: Dict[str, Any], modules: Any = None, auth: Any = None) -> FastAPI:
    """
    Build and configure the FastAPI app, wiring dependencies into app.state.

    This function initializes the core FastAPI application instance, sets up
    managers for sessions and prompts, configures the chat service, and mounts
    static frontend files.

    Args:
        brain_hub: The BrainHub instance, providing access to AI model statistics.
        config: A dictionary containing global configuration settings for the server.
        modules: The program's module registry (agent tools for /api/v1/agent runs).
        auth: The AuthService for protected routes (built from config when omitted).

    Returns:
        The fully configured FastAPI application instance.
    """
    SESSION_ROOT_DIR = Path(func.get_root_directory()) / "sessions" / "server"
    PROMPT_ROOT_DIR = Path(func.get_root_directory()) / "system"
    from ai.modules.server.services.chat import move_legacy_cli_sessions
    move_legacy_cli_sessions(SESSION_ROOT_DIR)

    app = FastAPI(title=_t("help.app_title"))

    # Include external routers
    from ai.modules.server.routers.sessions import router as sessions_router
    from ai.modules.server.routers.prompts import router as prompts_router
    from ai.modules.server.routers.agent import router as agent_router
    from ai.modules.server.routers.knowledge import router as knowledge_router
    from ai.modules.server.routers.instances import router as instances_router
    from ai.modules.server.routers.brain import router as brain_router
    from ai.modules.server.routers.embeddings import router as embeddings_router
    from ai.modules.server.routers.images import router as images_router
    from ai.modules.server.routers.model_configs import router as model_configs_router
    from ai.modules.server.routers.locale import router as locale_router
    from ai.modules.server.routers.auth import router as auth_router, require_device
    from ai.modules.server.services.auth import AuthService, CLIENT_HEADER
    from ai.modules.server.services.agent_runs import AgentRunService

    app.include_router(sessions_router)
    app.include_router(prompts_router)
    app.include_router(agent_router)
    app.include_router(knowledge_router)
    app.include_router(instances_router)
    app.include_router(brain_router)
    app.include_router(embeddings_router)
    app.include_router(images_router)
    app.include_router(model_configs_router)
    app.include_router(locale_router)
    app.include_router(auth_router)

    session_manager = SessionManager(SESSION_ROOT_DIR)
    app.state.session_manager = session_manager
    # Writes go to user/: system/ is rewritten from the shipped templates on every start.
    prompt_manager = PromptManager(PROMPT_ROOT_DIR, user_dir=Path(func.get_root_directory()) / "user")
    app.state.prompt_manager = prompt_manager
    chat_service = ChatService(brain_hub, SESSION_ROOT_DIR, config)
    app.state.chat_service = chat_service
    app.state.brain_hub = brain_hub
    app.state.modules = modules
    app.state.config = config
    auth = auth or AuthService(config)
    app.state.auth = auth
    agent_service = AgentRunService(brain_hub, config, modules, totp=auth.totp)
    app.state.agent_service = agent_service
    from ai.modules.server.services.attached_sessions import AttachedSessionHub
    app.state.attached_sessions = AttachedSessionHub(agent_service.totp_tools, totp=auth.totp)
    agent_service.attached = app.state.attached_sessions

    @app.post("/api/v1/chat/completions")
    @app.post("/api/v1/chat")
    async def chat_completions(request: Request, payload: ChatCompletionRequest):
        """
        Handle chat completions (streaming and non-streaming).

        Delegates the request processing to the ChatService instance stored in app.state.

        Args:
            request: The incoming FastAPI Request object.
            payload: The ChatCompletionRequest containing chat parameters.

        Returns:
            The response generated by the chat completion process.

        Raises:
            HTTPException: If the chat service is not configured.
        """
        if chat_service is None:
            raise HTTPException(status_code=500, detail=_t("error.chat_service_not_configured"))

        func.debug(
            f"Incoming chat request: model={payload.model!r}, system_prompt={payload.system_prompt!r}, "
            f"stream={payload.stream}, session_folder={payload.session_folder!r}, "
            f"session_id={payload.session_id!r}"
        )

        from ai.modules.server.services.client_access import requester_name, viewer
        client = dict(payload.client or {})
        if not client.get("host"):
            client["host"] = requester_name(request)  # a browser or an older client: who it is
        payload.client = client
        return await chat_service.chat_completion(payload, viewer=viewer(request))

    @app.get("/api/health")
    async def health(request: Request):
        """
        Provides a health check endpoint for the server.

        Returns:
            The server status, the most recently used loaded model key ("JARVIS" when none is
            loaded), whether a model is loaded, every loaded model (``models``, most recently used
            first) and how many may stay loaded (``max_loaded_models``, 0 = as many as fit), and
            the model keys a request may ask for (loadable configs only; ``/api/v1/model-configs``
            lists every config).
        """
        loaded = bool(brain_hub and brain_hub.orchestrator.llm is not None)
        return {
            "status": "online",
            "model": (brain_hub.current_model_id if loaded else None) or "JARVIS",
            "loaded": loaded,
            "models": brain_hub.loaded_models() if brain_hub else [],
            "max_loaded_models": brain_hub.max_loaded_models() if brain_hub else 0,
            "available": brain_hub.list_available_models() if brain_hub else [],
            # Relay mode: the Brain Server that runs inference (models above are its models).
            "relay": getattr(brain_hub, "relay_url", None),
            "api_level": API_LEVEL,
            "frontend": getattr(app.state, "frontend", {"version": None, "source": "none"}),
        }

    @app.get("/api/v1/stats")
    async def stats(model: Optional[str] = None):
        """
        Token counts of a loaded model (``?model=``; default the most recently used one):
        ``{"active": false}`` when it is not loaded, else ``model``, ``prompt_tokens``,
        ``total_tokens``, ``output_tokens``, ``window``, ``usage_percent``.
        """
        return brain_hub.get_stats(model)

    @app.post("/api/v1/model/load")
    async def load_model(payload: LoadModelRequest, device: dict = Depends(require_device)):
        """
        Loads a model config now, so the next chat does not wait for it (``ai models load``).
        It loads beside the models already loaded while there is room (SERVER_MAX_LOADED_MODELS);
        otherwise the least recently used one is unloaded, and ``on_busy`` says what happens when
        that one is in use by a chat or an agent run: ``wait`` (default), ``fail`` (409) or
        ``force`` (cancel the work, then unload it). A model already loaded is left as it is.

        Returns:
            ``{"status": "loaded", "model": <key>, "previous": <most recently used key before, or
            null>, "models": <loaded now>, "evicted": <keys unloaded to make room>}``.
        """
        from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
        previous = brain_hub.current_model_id if brain_hub.orchestrator.llm is not None else None
        before = brain_hub.loaded_models()
        key = brain_hub.model_key(payload.model)
        if key in before:
            # Already loaded: leave it (and the system prompt of whatever is using it) alone.
            return {"status": "loaded", "model": key, "previous": previous, "models": before, "evicted": []}
        try:
            # Off the event loop: a load (or a swap waiting for the model to be free) takes a while.
            await asyncio.to_thread(brain_hub.get_brain, payload.model.strip(), "", None, payload.on_busy)
        except ModelNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ModelBusyError as e:
            raise HTTPException(status_code=409, detail=str(e))
        except ModelLoadError as e:
            raise HTTPException(status_code=500, detail=str(e))
        models = brain_hub.loaded_models()
        evicted = [k for k in before if k not in models]
        auth.audit("load", device_id=device["device_id"], model=key, previous=previous, evicted=evicted)
        return {"status": "loaded", "model": key, "previous": previous, "models": models, "evicted": evicted}

    @app.post("/api/v1/model/unload")
    async def unload_model(request: Request, payload: Optional[UnloadModelRequest] = None,
                           device: dict = Depends(require_device)):
        """
        Frees one loaded model (``{"model": key}``) or all of them (no body) from RAM/VRAM; 409
        while what would be freed is in use, 404 for a model that is not loaded. The next chat
        request loads the model it names. In relay mode only the local clients are dropped: the
        Brain Server keeps its models loaded (other clients may be using them).

        Returns:
            ``{"status": "unloaded", "model": <what was unloaded, or null>, "models": <still loaded>}``.
        """
        from ai.modules.server.services import model_control
        # Off the event loop: unloading joins the generation thread and frees memory.
        result = await asyncio.to_thread(model_control.unload, brain_hub, agent_service,
                                         payload.model if payload else None)
        auth.audit("unload", device_id=device["device_id"], model=result["model"])
        return result

    @app.post("/api/v1/shutdown")
    async def shutdown(background_tasks: BackgroundTasks, device: dict = Depends(require_device)):
        """
        Unloads the model and stops the server, for every client. The reply is sent first.

        Raises:
            HTTPException 501: The app runs without a server module that can stop it.
        """
        stop = getattr(app.state, "shutdown_handler", None)
        if stop is None:
            raise HTTPException(status_code=501, detail=_t("error.shutdown_not_available"))
        func.out(_t("status.shutdown_requested", device=device['name']), level="WARNING")
        auth.audit("shutdown", device_id=device["device_id"])
        agent_service.cancel_current()
        background_tasks.add_task(stop)
        return {"status": "shutting_down"}

    func.log("Initializing FastAPI app with wired dependencies...")



    from ai.modules.server.services.frontend import resolve as resolve_frontend
    frontend_dir, frontend_info = resolve_frontend(config)
    app.state.frontend = frontend_info
    from ai.modules.server.routers.locale import web_locales
    from ai.modules.server.services.frontend import web_locales_dir
    app.state.web_locales = web_locales(web_locales_dir(config, frontend_dir))
    if frontend_dir is not None:
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="static_app")
        func.out(_t("status.frontend_served", frontend_info=frontend_info['version'] or '?', frontend_info1=frontend_info['source'], frontend_dir=frontend_dir))
    
    app.add_middleware(MIMETypeFixerMiddleware)

    @app.middleware("http")
    async def trusted_networks_only(request: Request, call_next):
        """
        Every route (API and web UI) answers only SERVER_TRUSTED_NETWORKS; pairing comes on top.
        Browsers also get a random ``jarvis_client`` id: until paired, a browser only sees the chat
        sessions it created (see services/client_access.py).
        """
        import secrets
        from ai.modules.server.services.auth import AuthError, CLIENT_ID_COOKIE, CLIENT_ID_TTL
        try:
            auth.check_network(request.client.host if request.client else "")
        except AuthError as e:
            return JSONResponse(status_code=e.status, content={"detail": e.detail})
        issued = None
        if not request.cookies.get(CLIENT_ID_COOKIE):
            issued = request.state.client_id = secrets.token_urlsafe(24)
        response = await call_next(request)
        if issued:
            response.set_cookie(CLIENT_ID_COOKIE, issued, max_age=CLIENT_ID_TTL, httponly=True,
                                samesite="strict", secure=request.url.scheme == "https", path="/")
        return response

    app.add_middleware(
        SameHostCORSMiddleware,
        # Explicit origins only: with credentials allowed, "*" would let any site use the cookie.
        allow_origins=_allowed_origins(config),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", CLIENT_HEADER],
    )
    # Added last, so it runs first: the network and pairing errors are in the request's language too.
    app.add_middleware(RequestLocaleMiddleware)
    return app


DEFAULT_ALLOWED_ORIGINS = ["http://localhost:4200", "http://127.0.0.1:4200"]


def _allowed_origins(config) -> list:
    """
    CORS origins from SERVER_ALLOWED_ORIGINS (a list), else the Angular dev server.

    Args:
        config: The global configuration dictionary.

    Returns:
        A list of allowed origin strings.
    """
    from ai.config import ProgramSetting
    try:
        origins = config.get(ProgramSetting.SERVER_ALLOWED_ORIGINS) if config is not None else None
    except Exception:
        origins = None
    if isinstance(origins, str):
        origins = [origins]
    return [o for o in (origins or DEFAULT_ALLOWED_ORIGINS) if o != "*"]


_request_host: "contextvars.ContextVar[str]" = contextvars.ContextVar("request_host", default="")


class SameHostCORSMiddleware(CORSMiddleware):
    """
    CORS for the configured origins plus any origin on the server's own hostname (another port,
    e.g. the Angular dev server at http://<host>:4200 calling http://<host>:9999). The session
    cookie is SameSite=Strict, so only same-host pages could use it anyway.
    """

    async def __call__(self, scope, receive, send):
        """
        Middleware execution hook. Sets the request host in the context variable.

        Args:
            scope: The ASGI scope dictionary.
            receive: The receive callable.
            send: The send callable.
        """
        if scope.get("type") == "http":
            host = dict(scope.get("headers") or []).get(b"host", b"").decode("latin-1")
            token = _request_host.set(host.rsplit(":", 1)[0].strip("[]").lower() if host else "")
            try:
                await super().__call__(scope, receive, send)
            finally:
                _request_host.reset(token)
            return
        await super().__call__(scope, receive, send)

    def is_allowed_origin(self, origin: str) -> bool:
        """
        Checks if an origin is allowed, either by explicit configuration or by matching
        the current server host.

        Args:
            origin: The origin string to check.

        Returns:
            True if the origin is allowed, False otherwise.
        """
        if super().is_allowed_origin(origin):
            return True
        try:
            hostname = (urlparse(origin).hostname or "").lower()
        except ValueError:
            return False
        return bool(hostname) and hostname == _request_host.get()