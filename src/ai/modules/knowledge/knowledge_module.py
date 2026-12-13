import os
import threading
from typing import Any, Iterable, List, Optional, Set

import ai.functions as func
from ai.modules.base_module import BaseModule
from ai.modules.knowledge.registry import KnowledgeRegistry, project_key
from ai.modules.knowledge.sources import SourceSpec, resolve_sources
from ai.modules.knowledge.store import KnowledgeStore
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key to look up.
        **kwargs: Additional keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.knowledge.knowledge_module.{key}", **kwargs)


class KnowledgeModule(BaseModule):
    """
    Module wrapper for the KnowledgeStore.

    Sources come from config (KNOWLEDGE_SOURCES), the pipeline ("knowledge"), --knowledge, runtime
    feeds and the per-project registry: sources used once in a project folder are remembered and
    loaded again whenever an agent works there (ensure_project). Its tools are offered to agents
    only while at least one source is loaded (plus the build tools, always).
    """

    def __init__(self, db_path: Optional[str] = None, use_vectors: bool = False,
                 config_sources: Optional[Iterable[Any]] = None, registry: Optional[KnowledgeRegistry] = None,
                 config: Any = None, **kwargs):
        """
        Initializes the KnowledgeModule.

        Args:
            db_path: Optional path to the knowledge base database.
            use_vectors: Whether to use vector embeddings for knowledge storage.
            config_sources: Iterable of source entries loaded from configuration.
            registry: The project registry instance to manage remembered sources.
            config: The overall configuration object.
            **kwargs: Additional keyword arguments passed to BaseModule.
        """
        super().__init__(module_name="knowledge", **kwargs)
        self.db_path = db_path
        self.use_vectors = use_vectors
        self.config_sources = list(config_sources or [])
        self.registry = registry
        self.config = config
        self.service = None
        self._projects_loaded = set()
        self._lock = threading.Lock()

    def initialize(self, *args, **kwargs):
        """
        Initializes the KnowledgeStore and KnowledgeService.

        This method sets up the core components of the knowledge module, ensuring thread safety.
        It also processes any configuration sources provided during initialization.

        Args:
            *args: Positional arguments passed to the base module's initialize method.
            **kwargs: Keyword arguments passed to the base module's initialize method.
        """
        from ai.modules.knowledge.builder import KnowledgeService
        with self._lock:
            if self._is_initialized:
                return
            self.registry = self.registry or KnowledgeRegistry()
            self._instance = KnowledgeStore(db_path=self.db_path, use_vectors=self.use_vectors)
            self.service = KnowledgeService(store=self._instance, registry=self.registry, config=self.config)
            self._instance.service = self.service
            self._is_initialized = True
        if self.config_sources:
            self.add_sources(self.config_sources, remember=False)

    def get_instance(self) -> KnowledgeStore:
        """
        Retrieves the initialized KnowledgeStore instance.

        If the module has not been initialized, it calls initialize() first.

        Returns:
            The KnowledgeStore instance.
        """
        if not self._is_initialized:
            self.initialize()
        return self._instance

    def add_sources(self, entries: Iterable[Any], base_dir: Optional[str] = None,
                    project: Optional[str] = None, remember: bool = True) -> List[SourceSpec]:
        """
        Resolves and loads source entries (paths or {"id","path","kind"} dicts).

        Sources already loaded from the same path are skipped. Errors during loading are logged, not raised.

        Args:
            entries: An iterable of source entries to load.
            base_dir: The base directory context for resolving paths. Defaults to None.
            project: The project context under which sources should be remembered in the registry. Defaults to None.
            remember: If True, registers the loaded sources for the specified project in the registry. Defaults to True.

        Returns:
            A list of SourceSpec objects that were successfully loaded.
        """
        store = self.get_instance()
        loaded: List[SourceSpec] = []
        for spec in resolve_sources(list(entries or []), base_dir=base_dir):
            if store.has_source_path(spec.path):
                loaded.append(spec)
                continue
            try:
                store.add_source(spec)
                loaded.append(spec)
            except FileNotFoundError as e:
                func.error(f"Knowledge: {e}")
            except Exception as e:
                func.error(_t("error.knowledge_load_failed", path=spec.path, e=e))
        owner = project or base_dir
        if remember and owner and loaded:
            try:
                self.registry.add_sources(owner, loaded)
            except Exception as e:
                func.error(_t("error.knowledge_remember_failed", e=e))
        return loaded

    def ensure_project(self, project: str) -> List[SourceSpec]:
        """
        Loads the sources registered for a project folder (once per process).

        This ensures that sources previously registered for a specific project are loaded into the current store.

        Args:
            project: The name or path of the project whose sources should be loaded.

        Returns:
            A list of SourceSpec objects that were loaded for the given project.
        """
        store = self.get_instance()
        key = project_key(project)
        specs = self.registry.sources(key)
        missing = [s for s in specs if not store.has_source_path(s.path)]
        loaded = []
        for spec in missing:
            try:
                store.add_source(spec)
                loaded.append(spec)
            except FileNotFoundError:
                func.log(f"Knowledge: registered source missing, skipped: {spec.path}", level="WARN")
            except Exception as e:
                func.error(_t("error.knowledge_load_failed", path=spec.path, e=e))
        if loaded and key not in self._projects_loaded:
            func.log(f"Knowledge: loaded {len(loaded)} registered source(s) for {key}")
        self._projects_loaded.add(key)
        return loaded

    def foreign_sources(self, project: str) -> Set[str]:
        """
        Ids of the sources registered for other project folders and not for ``project``.

        One process keeps a single store, so in a server every project an agent worked in adds
        its sources to it: a run in ``project`` must not see the ones that belong to another one.
        Sources from config, the pipeline or runtime feeds are not registered and stay visible.

        Args:
            project: The project context to check against.

        Returns:
            A set of source IDs belonging to other projects.
        """
        if self.registry is None:
            return set()
        key = project_key(project)
        own: Set[str] = set()
        others: Set[str] = set()
        for folder, entry in self.registry.projects().items():
            ids = {str(s.get("id") or os.path.basename(s["path"]))
                   for s in (entry or {}).get("sources", []) if isinstance(s, dict) and s.get("path")}
            (own if project_key(folder) == key else others).update(ids)
        return others - own

    def shutdown(self):
        """
        Cleans up the module resources by resetting the instance and state.
        """
        self._instance = None
        self.service = None
        self._is_initialized = False