import os
import threading
from typing import Any, Optional
import uvicorn
from fastapi import FastAPI

from ai import functions as func
from ai.services.history_manager import HistoryManager
from ai.modules.base_module import BaseModule

from ai.modules.server.brain_hub import BrainHub
from ai.modules.server.app import create_app  
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key (str): The translation key to look up.
        **kwargs: Additional keyword arguments to format into the string.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.server_module.{key}", **kwargs)


class JarvisServerModule(BaseModule):
    """
    A module wrapper for the JARVIS Brain Server.
    Respects the standard JARVIS module lifecycle.
    """
    def __init__(self, host: str = "0.0.0.0", port: int = 8000, **kwargs):
        """
        Initializes the Server Module configuration.

        Args:
            host (str): IP to bind the server to.
            port (int): Port for the API.
        """
        self.host = host
        self.port = port
        self.kwargs = kwargs
        
        self._brain_hub: Optional[BrainHub] = None
        self._fastapi_app: Optional[FastAPI] = None
        self._server_thread: Optional[threading.Thread] = None
        self._uvicorn_server: Optional[uvicorn.Server] = None

    def initialize(self, config: Any, orchestrator: Any, history_manager: HistoryManager):
        """
        Initializes the Server Brain and prepares the FastAPI application.
        
        Args:
            config (ProgramConfig): The global configuration.
            orchestrator (ModelOrchestrator): The existing model manager for the Main PC.
            history_manager (HistoryManager): Optional history manager (not directly used here
                                              but kept for compatibility with existing lifecycle).
        """
        if self._brain_hub:
            func.log("JarvisServerModule is already initialized.", level="WARN")
            return

        func.log(f"Initializing Brain Server on {self.host}:{self.port}...")

        # 1. Use the hub the caller prepared (it may already hold a loaded model), else build one
        self._brain_hub = self.kwargs.get("brain_hub")
        if self._brain_hub is None:
            self._brain_hub = BrainHub(config)
            self._brain_hub.orchestrator = orchestrator

        # 2. CREATE THE APP: Pass the config object so the endpoints can access state
        self._fastapi_app = create_app(self._brain_hub, config, modules=self.kwargs.get("modules"))
        # POST /api/v1/shutdown calls this after its reply is sent.
        self._fastapi_app.state.shutdown_handler = self.shutdown
        self._publish_local_token()

        # 3. Setup Uvicorn config
        uvicorn_config = uvicorn.Config(
            app=self._fastapi_app, 
            host=self.host, 
            port=self.port, 
            # Request lines (the web client polls health/stats) only with --print-log.
            log_level="warning" if func.LOCK_LOG else "info",
            access_log=not func.LOCK_LOG,
        )
        self._uvicorn_server = uvicorn.Server(uvicorn_config)

    def start(self):
        """
        Starts the server in a separate thread so it doesn't block 
        the main Program execution.
        """
        if not self._uvicorn_server:
            func.error(_t("error.server_not_initialized"))
            return

        func.out(_t("status.neural_link_starting", host=self.host, port=self.port))
        self._server_thread = threading.Thread(target=self._uvicorn_server.run, daemon=True)
        self._server_thread.start()
        self._server_thread.join()

    def _publish_local_token(self) -> None:
        """Lets this machine's CLI use the protected routes (``ai models load|unload``) unpaired."""
        from ai.services.local_server import local_token_path, remove_stale_tokens
        try:
            self._token_file = local_token_path(os.getpid())
            remove_stale_tokens(os.path.dirname(self._token_file))
            self._fastapi_app.state.auth.publish_local_token(self._token_file)
            import atexit
            atexit.register(self._remove_local_token)  # Ctrl+C / SIGTERM skip shutdown()
        except Exception as e:
            self._token_file = None
            func.error(_t("error.local_token_write_failed", e=e))

    def _remove_local_token(self) -> None:
        """Removes the local authentication token file upon process exit."""
        path = getattr(self, "_token_file", None)
        if path:
            try:
                os.remove(path)
            except OSError:
                pass
            self._token_file = None

    def get_instance(self) -> Optional[BrainHub]:
        """Returns the active BrainHub instance."""
        return self._brain_hub

    def shutdown(self):
        """Gracefully stops the API and releases model VRAM."""
        func.log("Shutting down Brain Server Module.")
        
        if self._uvicorn_server:
            self._uvicorn_server.should_exit = True
        self._remove_local_token()
            
        if self._brain_hub:
            self._brain_hub.unload_brain()
            
        self._brain_hub = None
        self._fastapi_app = None