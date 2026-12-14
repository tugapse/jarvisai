"""
Knowledge of every registered project at once, for the knowledge agent (``ai knowledge query``).

Each project gets its own KnowledgeStore: component keys are paths relative to the project
('src/main.py'), so two projects in one store would shadow each other. Results carry the
project label and the absolute file path, since the agent works from any folder.
"""

import os
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import ai.functions as func
from ai.modules.knowledge.project_paths import project_path
from ai.modules.knowledge.registry import KnowledgeRegistry, project_slug
from ai.modules.knowledge.store import KnowledgeStore
from ai.tools.knowledge.tools import KnowledgeTools
from ai.tools.base import tool
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.knowledge.multi.{key}", **kwargs)


def project_labels(projects: Iterable[str]) -> Dict[str, str]:
    """
    Short, unique label per project path: the folder name, or '<name>-<hash>' (the registry
    slug) when two projects share a folder name.
    """
    projects = [os.path.normpath(p) for p in projects]
    names: Dict[str, List[str]] = {}
    for p in projects:
        names.setdefault(os.path.basename(p.rstrip(os.sep)) or p, []).append(p)
    labels = {}
    for name, paths in names.items():
        for p in paths:
            labels[p] = name if len(paths) == 1 else project_slug(p)
    return labels


def _project_filter(project: Optional[str], labels: Dict[str, str]) -> Optional[set]:
    """
    The project folders ``project`` selects (label, folder name or path, case-insensitive), or
    None for all of them. An unknown name selects nothing.
    """
    if not project:
        return None
    wanted = str(project).strip()
    low = wanted.lower().rstrip("/\\")
    norm = os.path.normpath(os.path.expanduser(wanted))
    return {folder for folder, label in labels.items()
            if label == wanted or label.lower() == low or folder == norm
            or os.path.basename(folder.rstrip(os.sep)).lower() == low}


class MultiProjectKnowledge:
    """
    Read-only view over the knowledge of many projects. Implements the part of the KnowledgeStore
    interface the orchestrator and ContextEnricher use (search, neighbors, has_sources, ...).
    """

    def __init__(self, stores: Optional[Dict[str, Tuple[str, KnowledgeStore]]] = None):
        """
        Args:
            stores: label -> (project path, store).
        """
        self.stores: Dict[str, Tuple[str, KnowledgeStore]] = dict(stores or {})
        self.service = None  # nothing is built from here
        self.tools = MultiKnowledgeTools(self)

    @classmethod
    def from_registry(cls, registry: Optional[KnowledgeRegistry] = None, db_path: Optional[str] = None,
                      use_vectors: bool = False, background: bool = True,
                      project: Optional[str] = None) -> "MultiProjectKnowledge":
        """
        Loads the registered sources of every project in the knowledge registry.

        Args:
            background: Sync the semantic indexes in a background thread; False waits for them, so
                a one-shot search already gets the semantic results.
            project: Load only this project (label, folder name or path, as in resolve_project).
        """
        registry = registry or KnowledgeRegistry()
        projects = list(registry.projects().keys())
        labels = project_labels(projects)
        wanted = _project_filter(project, labels)
        stores: Dict[str, Tuple[str, KnowledgeStore]] = {}
        for folder in projects:
            if wanted is not None and os.path.normpath(folder) not in wanted:
                continue
            specs = registry.sources(folder)
            if not specs:
                continue
            store = KnowledgeStore(db_path=db_path, use_vectors=use_vectors, background=background)
            for spec in specs:
                try:
                    store.add_source(spec)
                except FileNotFoundError:
                    func.log(f"Knowledge: registered source missing, skipped: {spec.path}", level="WARN")
                except Exception as e:
                    func.error(_t("error.knowledge_load_failed", path=spec.path, e=e))
            if store.has_sources():
                stores[labels[os.path.normpath(folder)]] = (folder, store)
        func.log(f"Knowledge: {len(stores)} project(s) loaded for the knowledge agent")
        return cls(stores)

    # ------------------------------------------------------------------ projects

    def projects(self) -> List[Dict[str, Any]]:
        """One entry per project: label, path and what is loaded."""
        out = []
        for label, (path, store) in sorted(self.stores.items()):
            stats = store.stats()
            out.append({"project": label, "path": path, "components": stats["components"], "docs": stats["docs"],
                        "symbols": stats.get("symbols", 0)})
        return out

    def resolve_project(self, name: Optional[str]) -> Optional[str]:
        """Label of the project ``name`` refers to (label, folder name or path; case-insensitive)."""
        if not name:
            return None
        wanted = str(name).strip()
        if wanted in self.stores:
            return wanted
        low = wanted.lower().rstrip("/\\")
        norm = os.path.normpath(os.path.expanduser(wanted))
        for label, (path, _) in self.stores.items():
            if label.lower() == low or os.path.normpath(path) == norm or \
                    os.path.basename(path.rstrip(os.sep)).lower() == low:
                return label
        return None

    def _selected(self, project: Optional[str]) -> List[Tuple[str, str, KnowledgeStore]]:
        if project:
            label = self.resolve_project(project)
            if not label:
                return []
            path, store = self.stores[label]
            return [(label, path, store)]
        return [(label, path, store) for label, (path, store) in sorted(self.stores.items())]

    @staticmethod
    def file_path(root: str, path: str) -> Optional[str]:
        """Absolute path of the file a knowledge path refers to in ``root``, when it exists."""
        found = project_path(path, root)
        if not found:
            return None
        # The '@ROOT/...' part uses '/': normpath gives the OS's separators all along the path.
        return os.path.normpath(os.path.join(root, found[len("@ROOT/"):])) if found.startswith("@ROOT/") else found

    # ------------------------------------------------------------------ store interface

    def has_sources(self) -> bool:
        return bool(self.stores)

    def stats(self) -> Dict[str, Any]:
        return {"projects": len(self.stores),
                "components": sum(s.stats()["components"] for _, s in self.stores.values())}

    def list_sources(self) -> List[Dict[str, Any]]:
        out = []
        for label, (_, store) in sorted(self.stores.items()):
            out.extend({**s, "project": label} for s in store.list_sources())
        return out

    def search(self, query: str, top_k: int = 5, sources: Optional[Iterable[str]] = None,
               project: Optional[str] = None) -> List[Dict[str, Any]]:
        """Searches every (or one) project; scores are per project (best = 1), merged best first."""
        hits = []
        for label, root, store in self._selected(project):
            for h in store.search(query, top_k=top_k):
                hits.append({**h, "project": label, "file": self.file_path(root, h["path"]),
                             "path": f"{label}:{h['path']}"})
        hits.sort(key=lambda h: h.get("score", 0), reverse=True)
        return hits[:max(1, top_k)]

    def _first(self, project: Optional[str], fn: Callable[[KnowledgeStore], Any]) -> Tuple[Optional[str], Optional[str], Any, List[str]]:
        """First project where ``fn(store)`` gives a result, and the other projects that also have one."""
        found, also = None, []
        for label, root, store in self._selected(project):
            res = fn(store)
            if not res:
                continue
            if found is None:
                found = (label, root, res)
            else:
                also.append(label)
        if found is None:
            return None, None, None, []
        return found[0], found[1], found[2], also

    @staticmethod
    def split_path(path: str) -> Tuple[Optional[str], str]:
        """'project:src/x.py' -> ('project', 'src/x.py'); plain paths have no project."""
        path = str(path or "")
        if ":" in path and not os.path.isabs(path) and not path[1:3] == ":\\":
            head, rest = path.split(":", 1)
            if head and "/" not in head and "\\" not in head:
                return head, rest
        return None, path

    def _locate(self, path: str, project: Optional[str], fn: Callable[[KnowledgeStore, str], Any]):
        prefix, rel = self.split_path(path)
        if prefix and self.resolve_project(prefix):
            project = project or prefix
            path = rel
        return self._first(project, lambda s: fn(s, path))

    def neighbors(self, path: str, direction: str = "both", relation: Optional[str] = None,
                  sources: Optional[Iterable[str]] = None, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        label, _, res, also = self._locate(path, project, lambda s, p: s.neighbors(p, direction=direction, relation=relation))
        if res is None:
            return None
        return {**res, "project": label, **({"also_in": also} if also else {})}

    def get_component(self, path: str, sources: Optional[Iterable[str]] = None,
                      project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        label, root, res, also = self._locate(path, project, lambda s, p: s.get_component(p))
        if res is None:
            return None
        return {**res, "project": label, "file": self.file_path(root, res["path"]),
                **({"also_in": also} if also else {})}

    def read_doc(self, path: str, section: Optional[str] = None, sources: Optional[Iterable[str]] = None,
                 project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        label, _, res, also = self._locate(path, project, lambda s, p: s.read_doc(p, section=section))
        if res is None:
            return None
        return {**res, "project": label, **({"also_in": also} if also else {})}

    def find_symbol(self, name: str, sources: Optional[Iterable[str]] = None, limit: int = 10,
                    project: Optional[str] = None) -> List[Dict[str, Any]]:
        out = []
        for label, root, store in self._selected(project):
            for m in store.find_symbol(name, limit=limit):
                out.append({**m, "project": label, "file": self.file_path(root, m["path"])})
        return out[:limit * 2]

    # Nothing is edited in this mode: the staleness hooks are no-ops.
    def resolve_key(self, path: str, sources: Optional[Iterable[str]] = None) -> Optional[str]:
        return None

    def is_stale(self, key: str) -> bool:
        return False

    def mark_stale(self, path: str) -> bool:
        return False

    def stale_keys(self) -> List[str]:
        return []


class MultiKnowledgeTools(KnowledgeTools):
    """
    The knowledge tools of the knowledge agent: read-only, across all projects. A KnowledgeTools
    subclass, so it replaces the per-project category in the (shared) tool registry and back.
    """

    description = "Knowledge of all your projects: what each file does, symbols, dependencies and docs."

    def __init__(self, knowledge: MultiProjectKnowledge):
        super().__init__(knowledge)
        self.kb = knowledge

    def get_category_tools(self) -> List[Callable]:
        return list(self.get_tools().values())

    def get_tools(self) -> Dict[str, Callable]:
        return {
            "list_projects": self.list_projects,
            "search_knowledge": self.search_knowledge,
            "get_component": self.get_component,
            "knowledge_neighbors": self.knowledge_neighbors,
            "find_symbol": self.find_symbol,
            "read_doc": self.read_doc,
        }

    def get_build_tools(self) -> Dict[str, Callable]:
        return {}

    # Called by the orchestrator before each step; the agent filters by project instead.
    def set_scope(self, sources: Optional[List[str]]) -> None:
        pass

    def set_llm(self, llm: Any) -> None:
        pass

    def _unknown(self, project: Any) -> Optional[Dict[str, Any]]:
        if project and not self.kb.resolve_project(project):
            return {"status": "FAILED", "error": f"Unknown project '{project}'.",
                    "projects": [p["project"] for p in self.kb.projects()]}
        return None

    @tool
    def list_projects(self, **kwargs) -> Dict[str, Any]:
        """
        List the projects whose knowledge you can search, with their folder and size.

        Args:
            (none)

        Returns:
            projects: list of {project, path, components, docs}.
        """
        return {"status": "SUCCESS", "projects": self.kb.projects()}

    @tool
    def search_knowledge(self, **kwargs) -> Dict[str, Any]:
        """
        Search the knowledge of your projects (component summaries, documentation and the descriptions of
        every class/function) by meaning.
        Use it first to find which project and file is responsible for something.

        Args:
            query (string): What you are looking for, e.g. 'how are sessions saved'.
            project (string, optional): Only this project (name from list_projects). Default: all projects.
            top_k (int, optional): How many results. Default 6.

        Returns:
            results: best-first list of {project, path, file, summary, doc_sections, symbols}. Pass 'path' to the other tools.
        """
        query = kwargs.get("query") or kwargs.get("search")
        if not query:
            return {"status": "FAILED", "error": "Parameter 'query' is required."}
        project = kwargs.get("project")
        if self._unknown(project):
            return self._unknown(project)
        try:
            top_k = max(1, min(15, int(kwargs.get("top_k", 6) or 6)))
        except (TypeError, ValueError):
            top_k = 6
        try:
            hits = self.kb.search(str(query), top_k=top_k, project=project)
        except Exception as e:
            func.error(_t("error.search_failed", e=e))
            return {"status": "FAILED", "error": str(e)}
        if not hits:
            return {"status": "SUCCESS", "results": [], "note": f"Nothing found for '{query}'. Try other words."}
        results = []
        for h in hits:
            entry = {"project": h["project"], "path": h["path"], "kind": h["kind"],
                     "summary": " ".join((h.get("summary") or "").split())[:400]}
            if h.get("file"):
                entry["file"] = h["file"]
            if h.get("sections"):
                entry["doc_sections"] = h["sections"]
            if h.get("symbols"):
                entry["symbols"] = h["symbols"]
            results.append(entry)
        return {"status": "SUCCESS", "results": results}

    @tool
    def get_component(self, **kwargs) -> Dict[str, Any]:
        """
        Get the knowledge card of one source file: what it does, its classes/functions, which files
        it uses and which use it, env vars and external dependencies.

        Args:
            path (string): 'project:path' as returned by search_knowledge, or a plain (partial) path.
            project (string, optional): Only this project (name from list_projects). Default: all projects.

        Returns:
            The component card with its project; also_in lists other projects with a file of that path.
        """
        path = kwargs.get("path") or kwargs.get("file") or kwargs.get("component")
        if not path:
            return {"status": "FAILED", "error": "Parameter 'path' is required."}
        if self._unknown(kwargs.get("project")):
            return self._unknown(kwargs.get("project"))
        card = self.kb.get_component(str(path), project=kwargs.get("project"))
        if not card:
            return {"status": "FAILED", "error": f"'{path}' is not in the knowledge base. Try search_knowledge."}
        return {"status": "SUCCESS", **card}

    @tool
    def knowledge_neighbors(self, **kwargs) -> Dict[str, Any]:
        """
        Navigate a project's dependency graph: which files a file uses (out) and which use it (in).

        Args:
            path (string): 'project:path' as returned by search_knowledge, or a plain (partial) path.
            direction (string, optional): out, in or both. Default both.
            project (string, optional): Only this project (name from list_projects). Default: all projects.

        Returns:
            uses / used_by lists with the relation of each edge.
        """
        path = kwargs.get("path") or kwargs.get("file")
        if not path:
            return {"status": "FAILED", "error": "Parameter 'path' is required."}
        if self._unknown(kwargs.get("project")):
            return self._unknown(kwargs.get("project"))
        direction = str(kwargs.get("direction") or "both").lower()
        if direction not in ("in", "out", "both"):
            direction = "both"
        res = self.kb.neighbors(str(path), direction=direction, relation=kwargs.get("relation"),
                                project=kwargs.get("project"))
        if not res:
            return {"status": "FAILED", "error": f"'{path}' is not in the knowledge base."}
        return {"status": "SUCCESS", **res}

    @tool
    def find_symbol(self, **kwargs) -> Dict[str, Any]:
        """
        Find where a class, function, method or variable is defined, in any project, and what it does
        (description, params, returns, raises, side effects, calls) when described.

        Args:
            name (string): Symbol name, e.g. 'SessionManager'.
            project (string, optional): Only this project (name from list_projects). Default: all projects.

        Returns:
            matches: list of {project, symbol, kind, signature, path, file, description, ...} (empty fields left out).
        """
        name = kwargs.get("name") or kwargs.get("symbol") or kwargs.get("query")
        if not name:
            return {"status": "FAILED", "error": "Parameter 'name' is required."}
        if self._unknown(kwargs.get("project")):
            return self._unknown(kwargs.get("project"))
        matches = self.kb.find_symbol(str(name), project=kwargs.get("project"))
        if not matches:
            return {"status": "SUCCESS", "matches": [], "note": f"No symbol '{name}' in the knowledge base."}
        return {"status": "SUCCESS", "matches": matches}

    @tool
    def read_doc(self, **kwargs) -> Dict[str, Any]:
        """
        Read the documentation of a file. Without 'section' you get the list of sections and an overview;
        with 'section' you get that section's text.

        Args:
            path (string): 'project:path' as returned by search_knowledge, or a plain (partial) path.
            section (string, optional): Part of a section heading to read.
            project (string, optional): Only this project (name from list_projects). Default: all projects.

        Returns:
            The overview and sections, or the section text. FAILED when the file has no documentation.
        """
        path = kwargs.get("path") or kwargs.get("file")
        if not path:
            return {"status": "FAILED", "error": "Parameter 'path' is required."}
        if self._unknown(kwargs.get("project")):
            return self._unknown(kwargs.get("project"))
        res = self.kb.read_doc(str(path), section=kwargs.get("section"), project=kwargs.get("project"))
        if not res:
            return {"status": "FAILED", "error": f"No documentation for '{path}'."}
        if res.get("error"):
            return {"status": "FAILED", **res}
        return {"status": "SUCCESS", **res}
