import threading
from typing import Any, Dict, Optional

MAX_CACHED_INSTANCES = 32  # (scope, session) pairs kept open; the oldest is dropped beyond
import ai.functions as func
from ai.modules.base_module import BaseModule
from ai.core.llms.base_llm import BaseModel
from ai.modules.vector_memory.vector_memory import VectorMemory
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Arguments to format into the string.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.vector_memory.vector_memory_module.{key}", **kwargs)


class VectorMemoryModule(BaseModule):
    """
    A module wrapper for the VectorMemory system.
    This allows it to be managed by the ModuleRegistry and initialized
    with session-specific context when it becomes available.
    """
    def __init__(self, db_path: str, **kwargs):
        """
        Initializes the module wrapper. The actual VectorMemory is not created
        until initialize() is called.

        Args:
            db_path (str): Path to the persistent database directory.
            **kwargs: Additional arguments for VectorMemory (weights, llm_importance, etc.).
        """
        self.db_path = db_path
        super().__init__(module_name="vector_memory", **kwargs)
        self.kwargs = kwargs
        self._lock = threading.Lock()
        self._instances: Dict[tuple, VectorMemory] = {}

    def initialize(self, session_id: str, llm: Optional[BaseModel], scope_key: Optional[str] = None):
        """
        Initializes (or re-targets) the underlying VectorMemory instance.

        Calling it again with the same scope only updates the session id and LLM; a different
        scope (e.g. another workspace) opens that scope's collection.

        Args:
            session_id (str): The unique ID for the current session.
            llm (BaseModel): The LLM instance used for reflection.
            scope_key (str, optional): Key naming the memory collection (see resolve_ltm_scope).
        
        Returns:
            Optional[VectorMemory]: The initialized VectorMemory instance, or None if initialization fails.
        """
        scope_key = scope_key or session_id
        with self._lock:
            # One instance per (scope, session): several agent runs (server) may use memory at
            # once, each tagging its own session; they share the scope's collection and embedder.
            cached = self._instances.get((scope_key, session_id))
            if cached is not None:
                if llm is not None and cached.llm is not None:
                    cached.llm.llm = llm
                self._instance = cached
                self._is_initialized = True
                return cached

            func.log(f"Initializing VectorMemory (scope {scope_key})...")
            try:
                self._instance = VectorMemory(
                    session_id=session_id,
                    llm=llm,
                    db_path=self.db_path,
                    scope_key=scope_key,
                    **self.kwargs
                )
                self._is_initialized = True
                self._instances[(scope_key, session_id)] = self._instance
                while len(self._instances) > MAX_CACHED_INSTANCES:
                    self._instances.pop(next(iter(self._instances)))
                func.log("VectorMemoryModule initialized successfully.")
                return self._instance
            except Exception as e:
                func.error(_t("error.vector_memory_could_not_start", e=e))
                self._instance = None
                self._is_initialized = False
                return None

    def get_instance(self) -> Optional[VectorMemory]:
        """
        Returns the active VectorMemory instance, or None if the module has not been initialized.

        Returns:
            Optional[VectorMemory]: The initialized VectorMemory instance or None.
        """
        return self._instance

    def shutdown(self):
        """Handles any cleanup for the vector memory."""
        func.log("Shutting down VectorMemoryModule.")
        self._instances.clear()
        self._instance = None
        self._is_initialized = False