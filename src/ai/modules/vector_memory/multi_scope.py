"""Long-term memory of every project at once, for the knowledge agent (``ai knowledge query``).

Each LTM scope is its own ChromaDB collection named ``s_<md5(scope key)>``. Collections created
since this feature store their scope key in their metadata; older ones are recognised by hashing
the scopes we know of: 'global', and 'project:<path>' for every folder in the knowledge registry
or with saved agent sessions. Collections that match nothing are still searched, as 'other'.
Session scopes ('session:<id>') are left out: they are throwaway.
"""

import os
from typing import Any, Callable, Dict, Iterable, List, Optional

import ai.functions as func
from ai.tools.memory.tools import MEMORY_DATES_NOTE, REMEMBER_KINDS, MemoryTools, as_refs, memory_label, remember_report
from ai.modules.vector_memory.vector_memory import VectorMemory, get_chroma_client, scope_collection_name
from ai.tools.base import tool


GLOBAL_SCOPE = "global"
OTHER_LABEL = "other"


def known_project_paths() -> List[str]:
    """
    Identifies all potential project paths that might own a Long-Term Memory (LTM) collection.

    This function checks both the Knowledge Registry and active Agent Session Managers
    to gather a comprehensive list of directories relevant to project-specific memory.

    Returns:
        List[str]: A list of unique, absolute, normalized paths corresponding to known projects.
    """
    paths: List[str] = []
    try:
        from ai.modules.knowledge.registry import KnowledgeRegistry
        paths.extend(KnowledgeRegistry().projects().keys())
    except Exception as e:
        func.debug(f"LTM: could not read the knowledge registry: {e}")
    try:
        from ai.agents.session_manager import AgentSessionManager
        paths.extend(p["working_directory"] for p in AgentSessionManager.list_all_projects()
                     if p.get("working_directory") and p["working_directory"] != "Unknown")
    except Exception as e:
        func.debug(f"LTM: could not list session folders: {e}")
    return list(dict.fromkeys(os.path.normpath(os.path.abspath(p)) for p in paths))


class MultiScopeMemory:
    """
    Provides a unified, read-mostly interface over the memory collections of all known projects
    and the global scope.

    It acts as an orchestrator, allowing tools to query or write to memory across multiple
    isolated ChromaDB collections without needing to know the underlying scope structure.
    Only explicitly stated facts (e.g., 'remember' calls) are persisted; automatic agent
    episodes are excluded.
    """

    def __init__(self, db_path: str, session_id: str = "default", llm: Any = None,
                 project_paths: Optional[Iterable[str]] = None, **kwargs):
        """
        Initializes the MultiScopeMemory instance.

        Args:
            db_path (str): The file path to the ChromaDB directory.
            session_id (str): The ID for the current session.
            llm (Any): The Large Language Model instance to use for memory operations.
            project_paths (Optional[Iterable[str]]): An iterable of specific project paths to track.
                                                       If None, it uses known project paths.
            **kwargs: Additional keyword arguments passed to the underlying VectorMemory instances.
        """
        from ai.modules.knowledge.multi import project_labels
        self.db_path = db_path
        self.session_id = session_id
        self.llm = None
        self.kwargs = {k: v for k, v in kwargs.items() if k != "scope_key"}
        self.scope_key = "all"
        self.new_memories = 0
        paths = list(project_paths) if project_paths is not None else known_project_paths()
        self.labels = project_labels(paths)  # project path -> label
        self._llm = llm
        self.scopes: Dict[str, VectorMemory] = {}   # label -> memory
        self.scope_keys: Dict[str, str] = {}        # label -> scope key (writes)
        self._open_existing()
        self.tools = MultiMemoryTools(self)

    # ------------------------------------------------------------------ scopes

    def _memory(self, scope_key: Optional[str], collection_name: Optional[str] = None) -> VectorMemory:
        """
        Creates or retrieves a VectorMemory instance configured for a specific scope.

        Args:
            scope_key (Optional[str]): The unique identifier for the memory scope (e.g., 'global', 'project:/path').
            collection_name (Optional[str]): The specific ChromaDB collection name to use.

        Returns:
            VectorMemory: A configured memory instance.
        """
        return VectorMemory(session_id=self.session_id, llm=self._llm, db_path=self.db_path,
                            scope_key=scope_key or collection_name, collection_name=collection_name, **self.kwargs)

    def _open_existing(self) -> None:
        """
        Scans the ChromaDB directory to discover and initialize all existing memory collections.

        It maps collection names to their corresponding scope keys and labels, handling global,
        project-specific, and 'other' collections. Session scopes are ignored.
        """
        client = get_chroma_client(self.db_path)
        by_name = {scope_collection_name(GLOBAL_SCOPE): (GLOBAL_SCOPE, GLOBAL_SCOPE)}
        for path, label in self.labels.items():
            key = f"project:{path}"
            by_name[scope_collection_name(key)] = (key, label)
        others = 0
        for col in client.list_collections():
            name = getattr(col, "name", col)
            if not str(name).startswith("s_"):
                continue
            scope_key = (getattr(col, "metadata", None) or {}).get("scope_key")
            if scope_key and scope_key.startswith("session:"):
                continue
            if name in by_name:
                scope_key, label = by_name[name]
            elif scope_key == GLOBAL_SCOPE:
                label = GLOBAL_SCOPE
            elif scope_key and scope_key.startswith("project:"):
                path = os.path.normpath(scope_key[len("project:"):])
                label = self.labels.get(path) or os.path.basename(path.rstrip(os.sep)) or path
            else:
                others += 1
                scope_key, label = None, OTHER_LABEL if others == 1 else f"{OTHER_LABEL}-{others}"
            try:
                memory = self._memory(scope_key, collection_name=name)
                if memory.db.count() == 0:
                    continue
            except Exception as e:
                func.debug(f"LTM: could not open collection {name}: {e}")
                continue
            if label in self.scopes:
                label = f"{label}-{str(name)[2:8]}"
            self.scopes[label] = memory
            if scope_key:
                self.scope_keys[label] = scope_key
        func.log(f"LTM: {len(self.scopes)} memory scope(s) open for the knowledge agent: {', '.join(sorted(self.scopes))}")

    def projects(self) -> List[Dict[str, Any]]:
        """
        Returns a list summarizing the memory usage across all currently loaded scopes.

        Returns:
            List[Dict[str, Any]]: A list where each dictionary contains the scope label
                                   and the count of memories stored in that scope.
        """
        return [{"project": label, "memories": mem.db.count()} for label, mem in sorted(self.scopes.items())]

    def resolve_project(self, name: Optional[str]) -> Optional[str]:
        """
        Resolves a given name (which could be a label, folder name, or path) to a known scope label.

        Args:
            name (Optional[str]): The name to resolve.

        Returns:
            Optional[str]: The corresponding scope label if found, otherwise None.
        """
        if not name:
            return None
        wanted = str(name).strip()
        low = wanted.lower().rstrip("/\\")
        for label in list(self.scopes) + list(self.labels.values()):
            if label.lower() == low:
                return label
        norm = os.path.normpath(os.path.abspath(os.path.expanduser(wanted)))
        if norm in self.labels:
            return self.labels[norm]
        for path, label in self.labels.items():
            if os.path.basename(path.rstrip(os.sep)).lower() == low:
                return label
        return None

    def _writable(self, label: Optional[str]) -> Optional[VectorMemory]:
        """
        Determines and returns the appropriate VectorMemory instance for writing.

        If a label is provided, it attempts to find the corresponding memory scope. If not found,
        it creates a new one (either global or project-specific).

        Args:
            label (Optional[str]): The desired scope label. Defaults to GLOBAL_SCOPE.

        Returns:
            Optional[VectorMemory]: The memory instance ready for writing, or None if the project is unknown.
        """
        label = label or GLOBAL_SCOPE
        if label in self.scopes and label in self.scope_keys:
            return self.scopes[label]
        if label == GLOBAL_SCOPE:
            key = GLOBAL_SCOPE
        else:
            path = next((p for p, l in self.labels.items() if l == label), None)
            if not path:
                return None
            key = f"project:{path}"
        memory = self._memory(key)
        self.scopes[label] = memory
        self.scope_keys[label] = key
        return memory

    # ------------------------------------------------------------------ VectorMemory interface

    def search(self, query: str, top_k: int = 5, types: Optional[Iterable[str]] = None,
               min_relevance: float = 0.0, touch: bool = True, project: Optional[str] = None,
               skip_stale: bool = False) -> List[Dict[str, Any]]:
        """
        Searches across one or all loaded memory scopes, merging results by score.

        Args:
            query (str): The search query string.
            top_k (int): The maximum number of results to return from each scope.
            types (Optional[Iterable[str]]): Filters results by memory type (e.g., 'fact', 'decision').
            min_relevance (float): The minimum relevance score required for a hit to be returned.
            touch (bool): Whether to update the timestamp of retrieved memories.
            project (Optional[str]): If specified, limits the search to a single resolved project scope.
            skip_stale (bool): If true, skips memories marked as stale.

        Returns:
            List[Dict[str, Any]]: A list of memory hits, sorted by score, each augmented with its 'project' label.
        """
        if project:
            label = self.resolve_project(project)
            selected = {label: self.scopes[label]} if label in self.scopes else {}
        else:
            selected = self.scopes
        hits: List[Dict[str, Any]] = []
        for label, memory in selected.items():
            try:
                for h in memory.search(query, top_k=top_k, types=types, min_relevance=min_relevance, touch=touch,
                                       skip_stale=skip_stale):
                    hits.append({**h, "project": label})
            except Exception as e:
                func.debug(f"LTM: search in '{label}' failed: {e}")
        hits.sort(key=lambda h: h.get("score", 0), reverse=True)
        return hits[:top_k]

    def retrieve_memories(self, query: str, top_k: int = 5, types: Optional[Iterable[str]] = None,
                          min_relevance: float = 0.0) -> List[str]:
        """
        Searches the memory and returns formatted strings of the retrieved content, prefixed with the project label.

        Args:
            query (str): The search query.
            top_k (int): The number of results to retrieve.
            types (Optional[Iterable[str]]): Filters results by memory type.
            min_relevance (float): Minimum relevance score.

        Returns:
            List[str]: Formatted strings containing the project label and content of the retrieved memories.
        """
        return [f"[{h['project']}] {h['content']}" for h in self.search(query, top_k, types, min_relevance)]

    def add_memory(self, content: str, source: str, memory_type: str = "observation",
                   metadata: Optional[Dict[str, Any]] = None, project: Optional[str] = None,
                   files: Optional[Iterable[str]] = None) -> Optional[str]:
        """
        Stores a fact or observation into the appropriate memory scope.

        Note: Only memory types defined in REMEMBER_KINDS are stored; others are dropped.

        Args:
            content (str): The textual content of the memory to store.
            source (str): The origin of the memory (e.g., 'USER', 'AGENT').
            memory_type (str): The classification of the memory (must be in REMEMBER_KINDS).
            metadata (Optional[Dict[str, Any]]): Additional metadata to associate with the memory.
            project (Optional[str]): The specific project label where the memory should be stored.
            files (Optional[Iterable[str]]): Paths to files to embed with the memory.

        Returns:
            Optional[str]: The ID of the newly created memory, or None if the memory type is not recognized.

        Raises:
            ValueError: If the provided project label cannot be resolved to a known scope.
        """
        if memory_type not in REMEMBER_KINDS:
            return None
        memory = self._writable(project)
        if memory is None:
            raise ValueError(f"Unknown project '{project}'.")
        return memory.add_memory(content, source=source, memory_type=memory_type, metadata=metadata, files=files)

    def remember(self, content: str, kind: str = "fact", source: str = "AGENT",
                 replaces: Optional[Iterable[str]] = None, project: Optional[str] = None) -> Dict[str, Any]:
        """
        Stores a durable fact into the specified project's memory, potentially superseding older memories.

        If IDs in ``replaces`` exist in other scopes, this method attempts to supersede them there as well.

        Args:
            content (str): The fact to be remembered.
            kind (str): The type of memory (e.g., 'fact', 'decision', 'user_preference'). Defaults to 'fact'.
            source (str): The source of the fact (e.g., 'AGENT').
            replaces (Optional[Iterable[str]]): A list of memory IDs (m-...) that this new memory corrects or changes.
            project (Optional[str]): The project label where the memory should be saved. Defaults to global scope.

        Returns:
            Dict[str, Any]: A report detailing the result, including any superseded memories and unknown references.

        Raises:
            ValueError: If the provided project label cannot be resolved to a known scope.
        """
        memory = self._writable(project)
        if memory is None:
            raise ValueError(f"Unknown project '{project}'.")
        result = memory.remember(content, kind=kind, source=source, replaces=replaces)
        if result.get("unknown") and result.get("id"):
            unknown = []
            for ref in result["unknown"]:
                for other in self.scopes.values():
                    if other is memory:
                        continue
                    found, _ = other.resolve_ids([ref])
                    if found:
                        result["superseded"] = list(result.get("superseded") or []) + other.supersede(found, result["id"])
                        break
                else:
                    unknown.append(ref)
            result["unknown"] = unknown
        return result

    def trigger_reflection(self, lookback_k: int = 30) -> int:
        """
        Triggers a reflection process across the managed scopes.

        Args:
            lookback_k (int): The number of past memories to consider for reflection.

        Returns:
            int: The number of memories processed or reflected upon.
        """
        return 0

    def expire_old(self) -> int:
        """
        Marks or deletes old memories across the managed scopes.

        Returns:
            int: The count of memories that were expired.
        """
        return 0  # the knowledge agent only reads other projects' memory


class MultiMemoryTools(MemoryTools):
    """
    A collection of tools that provide unified access to the Long-Term Memory across all managed projects.

    This class exposes methods like 'query_memory' and 'remember' that operate across the
    entire memory landscape, abstracting away the complexity of multiple ChromaDB collections.
    """

    description = "Long-term memory of all your projects: decisions, preferences and facts."

    def get_tools(self) -> Dict[str, Callable]:
        """
        Returns the dictionary mapping tool names to their callable implementations.

        Returns:
            Dict[str, Callable]: A dictionary containing the available memory tools.
        """
        return {"query_memory": self.query_memory, "remember": self.remember}

    @tool
    def query_memory(self, **kwargs) -> Dict[str, Any]:
        """
        Recalls facts from the long-term memory of all projects or a specified project.

        This searches every project and the global memory unless a specific project is named.

        Args:
            **kwargs: Arguments passed to the tool, including:
                query (string): A specific question to ask the memory.
                project (string, optional): Limits the search to a specific project's memory (e.g., 'global').
                top_k (int, optional): The maximum number of memory fragments to return. Defaults to 5.
                kind (string, optional): Filters results by memory type (e.g., 'decision', 'fact').

        Returns:
            Dict[str, Any]: A dictionary containing the status, results (formatted memory strings),
                             the total count of hits, and a note regarding date information.
        """
        query = kwargs.get("query") or kwargs.get("search")
        if not query:
            return {"status": "FAILED", "error": "Parameter 'query' is required."}
        memory: MultiScopeMemory = self.vector_memory
        project = kwargs.get("project")
        if project and not memory.resolve_project(project):
            return {"status": "FAILED", "error": f"Unknown project '{project}'.",
                    "projects": [p["project"] for p in memory.projects()]}
        try:
            top_k = max(1, min(15, int(kwargs.get("top_k", 5) or 5)))
        except (TypeError, ValueError):
            top_k = 5
        kind = kwargs.get("kind") or kwargs.get("type")
        try:
            hits = memory.search(str(query), top_k=top_k, types=[kind] if kind else None, project=project)
        except Exception as e:
            func.error(f"query_memory failed: {e}")
            return {"status": "FAILED", "error": str(e)}
        if not hits:
            return {"status": "SUCCESS", "results": [], "note": f"No memories found for '{query}'."}
        return {"status": "SUCCESS", "results": [f"[{h['project']}][{memory_label(h)}] {h['content']}" for h in hits],
                "count": len(hits), "note": MEMORY_DATES_NOTE}

    @tool
    def remember(self, **kwargs) -> Dict[str, Any]:
        """
        Saves a durable fact into the memory system.

        This function allows the user to explicitly record a piece of information that should
        be recalled later by the agent or other processes.

        Args:
            **kwargs: Arguments passed to the tool, including:
                fact (string): The core fact to be stored (can be passed as 'content' or 'text').
                project (string, optional): The project label where the fact belongs. Defaults to global memory.
                kind (string, optional): The classification of the fact ('decision', 'user_preference', or 'fact'). Defaults to 'fact'.
                replaces (list, optional): A list of memory IDs (m-...) that this new memory supersedes.

        Returns:
            Dict[str, Any]: A report indicating success, the memory ID, and details of any memories that were superseded.
        """
        fact = kwargs.get("fact") or kwargs.get("content") or kwargs.get("text")
        if not fact or not str(fact).strip():
            return {"status": "FAILED", "error": "Parameter 'fact' is required."}
        memory: MultiScopeMemory = self.vector_memory
        project = kwargs.get("project")
        label = memory.resolve_project(project) if project else GLOBAL_SCOPE
        if not label:
            return {"status": "FAILED", "error": f"Unknown project '{project}'.",
                    "projects": sorted(set(memory.labels.values()))}
        kind = str(kwargs.get("kind") or "fact").strip().lower()
        if kind not in REMEMBER_KINDS:
            kind = "fact"
        try:
            result = memory.remember(str(fact), kind=kind, replaces=as_refs(kwargs.get("replaces")), project=label)
        except Exception as e:
            func.error(f"remember failed: {e}")
            return {"status": "FAILED", "error": str(e)}
        return {**remember_report(result, kind), "saved_in": label}