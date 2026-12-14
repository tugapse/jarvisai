"""
Direct access to the knowledge base, without an agent: search, component cards, graph links,
docs and symbols across the registered projects (``ai knowledge search|show|links|doc|symbol|shell``).

KnowledgeExplorer keeps the last search results, so later lookups can refer to a hit by its number
("3" or "#3") instead of its path. It holds no user-facing text: callers render what it returns.
"""

import re
from typing import Any, Dict, List, Optional

from ai.modules.knowledge.multi import MultiProjectKnowledge

DIRECTIONS = ("both", "in", "out")
_REF = re.compile(r"^#?(\d+)$")


def open_knowledge(module: Any = None, use_vectors: Optional[bool] = None,
                   project: Optional[str] = None, config: Any = None) -> MultiProjectKnowledge:
    """
    Loads the knowledge of every registered project (or only ``project``), waiting for the
    semantic indexes so the first search already uses them.

    Args:
        module: The KnowledgeModule, for its registry, database folder and semantic setting.
        config: The ProgramConfig to read those settings from when no module is loaded (the
            maintenance commands run before the modules are).
        use_vectors: Overrides the module's semantic setting (False: keyword search only).
        project: Load only this project.
    """
    db_path = getattr(module, "db_path", None)
    semantic = getattr(module, "use_vectors", False)
    if module is None and config is not None:
        from ai.services.module_registry import knowledge_settings
        db_path, semantic = knowledge_settings(config)
    if use_vectors is not None:
        semantic = use_vectors
    return MultiProjectKnowledge.from_registry(
        registry=getattr(module, "registry", None), db_path=db_path,
        use_vectors=bool(semantic), background=False, project=project,
    )


class KnowledgeExplorer:
    """Queries a MultiProjectKnowledge and remembers the last search results."""

    def __init__(self, kb: MultiProjectKnowledge, project: Optional[str] = None, top_k: int = 8):
        self.kb = kb
        self.project: Optional[str] = kb.resolve_project(project) if project else None
        self.top_k = max(1, int(top_k))
        self.query: str = ""
        self.results: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------ scope

    def projects(self) -> List[Dict[str, Any]]:
        return self.kb.projects()

    def set_project(self, name: Optional[str]) -> bool:
        """Restricts the lookups to one project; None, '' or 'all' clears it. False if unknown."""
        if not name or str(name).strip().lower() in ("all", "*"):
            self.project = None
            return True
        label = self.kb.resolve_project(name)
        if not label:
            return False
        self.project = label
        return True

    def set_top_k(self, value: Any) -> bool:
        try:
            top_k = int(value)
        except (TypeError, ValueError):
            return False
        if top_k < 1:
            return False
        self.top_k = top_k
        return True

    def semantic(self) -> bool:
        """Whether any loaded project has a ready semantic index."""
        for _, store in self.kb.stores.values():
            if any(s.get("semantic") for s in store.list_sources()):
                return True
        return False

    # ------------------------------------------------------------------ lookups

    def search(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Hybrid search; the hits become the numbered results later lookups can refer to."""
        query = (query or "").strip()
        if not query:
            return []
        self.query = query
        self.results = self.kb.search(query, top_k=top_k or self.top_k, project=self.project)
        return self.results

    def resolve(self, ref: str) -> str:
        """The path a reference names: the number of a last-search hit, or the path itself."""
        ref = str(ref or "").strip()
        match = _REF.match(ref)
        if match:
            n = int(match.group(1))
            if 1 <= n <= len(self.results):
                return self.results[n - 1]["path"]
        return ref

    def show(self, ref: str) -> Optional[Dict[str, Any]]:
        return self.kb.get_component(self.resolve(ref), project=self.project)

    def links(self, ref: str, direction: str = "both") -> Optional[Dict[str, Any]]:
        direction = direction if direction in DIRECTIONS else "both"
        return self.kb.neighbors(self.resolve(ref), direction=direction, project=self.project)

    def doc(self, ref: str, section: Optional[str] = None) -> Optional[Dict[str, Any]]:
        return self.kb.read_doc(self.resolve(ref), section=section or None, project=self.project)

    def symbol(self, name: str) -> List[Dict[str, Any]]:
        name = (name or "").strip()
        return self.kb.find_symbol(name, project=self.project) if name else []

    # ------------------------------------------------------------------ hand-off to the agent

    def ask_prompt(self, question: str, limit: int = 8) -> str:
        """
        The question for the knowledge agent, with the last search results as the starting point
        (the agent reads this, so it is not localized).
        """
        question = (question or "").strip() or self.query
        if not self.results:
            return question
        lines = [question, "", f"Start from these knowledge search results for '{self.query}':"]
        for hit in self.results[:limit]:
            summary = " ".join((hit.get("summary") or "").split())[:160]
            lines.append(f"- {hit['path']}" + (f": {summary}" if summary else ""))
        return "\n".join(lines)
