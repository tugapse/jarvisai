"""
Long-term memory of every project at once, for the knowledge agent (``ai knowledge query``).

Each LTM scope is its own ChromaDB collection named ``s_<md5(scope key)>``. Collections created
since this feature store their scope key in their metadata; older ones are recognised by hashing
the scopes we know of: 'global', and 'project:<path>' for every folder in the knowledge registry
or with saved agent sessions. Collections that match nothing are still searched, as 'other'.
Session scopes ('session:<id>') are left out: they are throwaway.
"""

import os
from typing import Any, Callable, Dict, Iterable, List, Optional

import ai.functions as func
from ai.modules.vector_memory.memory_tools import MEMORY_DATES_NOTE, REMEMBER_KINDS, MemoryTools, as_refs, memory_label, remember_report
from ai.modules.vector_memory.vector_memory import VectorMemory, get_chroma_client, scope_collection_name
from ai.tools.base import tool

GLOBAL_SCOPE = "global"
OTHER_LABEL = "other"


def known_project_paths() -> List[str]:
    """Folders that may own an LTM collection: knowledge registry projects and agent session folders."""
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
    Read-mostly view over the memory collections of all projects plus the global one. It keeps
    the VectorMemory interface the orchestrator, ContextEnricher and MemoryTools use.

    Only facts stated on purpose (``remember``: decision, user_preference, fact) are written:
    they go to the global scope, or to a project's scope when one is named. Automatic memories
    (episodes, distilled tool output) of the knowledge agent itself are not kept.
    """

    def __init__(self, db_path: str, session_id: str = "default", llm: Any = None,
                 project_paths: Optional[Iterable[str]] = None, **kwargs):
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
        return VectorMemory(session_id=self.session_id, llm=self._llm, db_path=self.db_path,
                            scope_key=scope_key or collection_name, collection_name=collection_name, **self.kwargs)

    def _open_existing(self) -> None:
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
        return [{"project": label, "memories": mem.db.count()} for label, mem in sorted(self.scopes.items())]

    def resolve_project(self, name: Optional[str]) -> Optional[str]:
        """Label for ``name`` (a label, folder name or path), among open scopes and known projects."""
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
        """The memory to write to: a project's scope, or the global one (opened on demand)."""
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
        """Searches every scope (or one) and merges the hits by score; each hit has its 'project'."""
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
        return [f"[{h['project']}] {h['content']}" for h in self.search(query, top_k, types, min_relevance)]

    def add_memory(self, content: str, source: str, memory_type: str = "observation",
                   metadata: Optional[Dict[str, Any]] = None, project: Optional[str] = None,
                   files: Optional[Iterable[str]] = None) -> Optional[str]:
        """Stores facts stated on purpose (see the class docstring); other kinds are dropped."""
        if memory_type not in REMEMBER_KINDS:
            return None
        memory = self._writable(project)
        if memory is None:
            raise ValueError(f"Unknown project '{project}'.")
        return memory.add_memory(content, source=source, memory_type=memory_type, metadata=metadata, files=files)

    def remember(self, content: str, kind: str = "fact", source: str = "AGENT",
                 replaces: Optional[Iterable[str]] = None, project: Optional[str] = None) -> Dict[str, Any]:
        """
        VectorMemory.remember() in the project's scope (or the global one). Ids in ``replaces``
        that live in another scope are superseded there too.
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
        return 0

    def expire_old(self) -> int:
        return 0  # the knowledge agent only reads other projects' memory


class MultiMemoryTools(MemoryTools):
    """query_memory / remember over the memory of all projects."""

    description = "Long-term memory of all your projects: decisions, preferences and facts."

    def get_tools(self) -> Dict[str, Callable]:
        return {"query_memory": self.query_memory, "remember": self.remember}

    @tool
    def query_memory(self, **kwargs) -> Dict[str, Any]:
        """
        Recall facts from the long-term memory of your projects: decisions, user preferences, results of
        earlier tasks. Searches every project and the global memory unless you name a project.

        Args:
            query (string): A specific question, e.g. 'Which database did we choose for the web app?'.
            project (string, optional): Only this project's memory ('global' for the shared one). Default: all.
            top_k (int, optional): How many memory fragments to return. Default 5.
            kind (string, optional): Only this kind: decision, user_preference, fact, episode, reflection.

        Returns:
            results: the most relevant memories, best first, as '[project][kind · date written · m-id] content'.
            When two disagree, the newer one is current.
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
        Save one durable fact the user told you, so it can be recalled later (also by the agents working
        in that project). Write a self-contained sentence.

        Args:
            fact (string): The fact, e.g. 'The web app uses PostgreSQL; decided on 2026-11-30.'.
            project (string, optional): The project it is about, so it is saved in that project's memory. Default: global memory.
            kind (string, optional): decision, user_preference or fact. Default fact.
            replaces (list, optional): ids (m-...) from query_memory of memories this one corrects or changes; they are marked out of date.

        Returns:
            status SUCCESS with the memory id and where it was saved; 'superseded' lists older memories it made
            out of date (it also finds them itself).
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
