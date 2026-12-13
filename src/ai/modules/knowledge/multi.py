"""Knowledge of every registered project at once, for the knowledge agent (``ai knowledge query``).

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
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.knowledge.multi.{key}", **kwargs)


def project_labels(projects: Iterable[str]) -> Dict[str, str]:
    """
    Generates short, unique labels for a collection of project paths.

    If two projects share the same folder name, the registry slug (project_slug)
    is used as the label to ensure uniqueness.

    Args:
        projects: An iterable of absolute or relative project paths.

    Returns:
        A dictionary mapping each project path to its unique label.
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


class MultiProjectKnowledge:
    """
    Read-only view over the knowledge of many projects. Implements the part of the KnowledgeStore
    interface the orchestrator and ContextEnricher use (search, neighbors, has_sources, ...).
    """

    def __init__(self, stores: Optional[Dict[str, Tuple[str, KnowledgeStore]]] = None):
        """
        Initializes the MultiProjectKnowledge instance.

        Args:
            stores: A dictionary mapping project labels to a tuple containing
                    (project path, KnowledgeStore instance).
        """
        self.stores: Dict[str, Tuple[str, KnowledgeStore]] = dict(stores or {})
        self.service = None  # nothing is built from here
        self.tools = MultiKnowledgeTools(self)

    @classmethod
    def from_registry(cls, registry: Optional[KnowledgeRegistry] = None, db_path: Optional[str] = None,
                      use_vectors: bool = False) -> "MultiProjectKnowledge":
        """
        Loads the registered sources of every project in the knowledge registry.

        This method iterates through all registered projects, initializes a KnowledgeStore
        for each, populates it with sources, and returns a MultiProjectKnowledge instance.

        Args:
            registry: An optional KnowledgeRegistry instance to use. Defaults to a new instance.
            db_path: The path to the database file for the KnowledgeStore.
            use_vectors: Whether to enable vector storage in the KnowledgeStore.

        Returns:
            A fully initialized MultiProjectKnowledge instance.
        """
        registry = registry or KnowledgeRegistry()
        projects = list(registry.projects().keys())
        labels = project_labels(projects)
        stores: Dict[str, Tuple[str, KnowledgeStore]] = {}
        for project in projects:
            specs = registry.sources(project)
            if not specs:
                continue
            store = KnowledgeStore(db_path=db_path, use_vectors=use_vectors)
            for spec in specs:
                try:
                    store.add_source(spec)
                except FileNotFoundError:
                    func.log(f"Knowledge: registered source missing, skipped: {spec.path}", level="WARN")
                except Exception as e:
                    func.error(_t("error.knowledge_load_failed", path=spec.path, e=e))
            if store.has_sources():
                stores[labels[os.path.normpath(project)]] = (project, store)
        func.log(f"Knowledge: {len(stores)} project(s) loaded for the knowledge agent")
        return cls(stores)

    # ------------------------------------------------------------------ projects

    def projects(self) -> List[Dict[str, Any]]:
        """
        Returns a list detailing every loaded project.

        Each entry includes the project label, its absolute path, and statistics
        about the knowledge loaded (components, documents, symbols).

        Returns:
            A list of dictionaries, one for each project.
        """
        out = []
        for label, (path, store) in sorted(self.stores.items()):
            stats = store.stats()
            out.append({"project": label, "path": path, "components": stats["components"], "docs": stats["docs"],
                        "symbols": stats.get("symbols", 0)})
        return out

    def resolve_project(self, name: Optional[str]) -> Optional[str]:
        """
        Resolves a given name (label, folder name, or path) to its canonical project label.

        The resolution is case-insensitive and attempts to match against labels,
        folder names, or full paths.

        Args:
            name: The name or path string to resolve.

        Returns:
            The canonical project label if found, otherwise None.
        """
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
        """
        Selects the relevant project(s) based on the provided project name.

        If a project name is given, it resolves it and returns only that project's data.
        If None, it returns all loaded projects.

        Args:
            project: The project name or label to select.

        Returns:
            A list of tuples, where each tuple contains (label, path, KnowledgeStore).
        """
        if project:
            label = self.resolve_project(project)
            if not label:
                return []
            path, store = self.stores[label]
            return [(label, path, store)]
        return [(label, path, store) for label, (path, store) in sorted(self.stores.items())]

    @staticmethod
    def file_path(root: str, path: str) -> Optional[str]:
        """
        Calculates the absolute file path corresponding to a knowledge path within a given project root.

        Args:
            root: The absolute path to the project root directory.
            path: The relative or project-prefixed path from the knowledge store.

        Returns:
            The absolute path string if found, otherwise None.
        """
        found = project_path(path, root)
        if not found:
            return None
        # The '@ROOT/...' part uses '/': normpath gives the OS's separators all along the path.
        return os.path.normpath(os.path.join(root, found[len("@ROOT/"):])) if found.startswith("@ROOT/") else found

    # ------------------------------------------------------------------ store interface

    def has_sources(self) -> bool:
        """
        Checks if any knowledge sources have been loaded across all projects.

        Returns:
            True if at least one project has loaded sources, False otherwise.
        """
        return bool(self.stores)

    def stats(self) -> Dict[str, Any]:
        """
        Aggregates statistics across all loaded projects.

        Returns:
            A dictionary containing the total number of projects and the sum of all
            component counts across all stores.
        """
        return {"projects": len(self.stores),
                "components": sum(s.stats()["components"] for _, s in self.stores.values())}

    def list_sources(self) -> List[Dict[str, Any]]:
        """
        Aggregates and returns a list of all known sources from all projects.

        Each source entry is augmented with its corresponding project label.

        Returns:
            A list of dictionaries, where each dictionary represents a source,
            including its project label.
        """
        out = []
        for label, (_, store) in sorted(self.stores.items()):
            out.extend({**s, "project": label} for s in store.list_sources())
        return out

    def search(self, query: str, top_k: int = 5, sources: Optional[Iterable[str]] = None,
               project: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Searches the knowledge across all (or a specified) project(s) based on a query.

        Scores are calculated per project, and the results are merged and sorted by the best score.

        Args:
            query: The search string.
            top_k: The maximum number of results to return per project (used for initial filtering).
            sources: An iterable of specific source paths to search within.
            project: The label or name of the project to restrict the search to.

        Returns:
            A list of the top results, each enriched with project and absolute file path information.
        """
        hits = []
        for label, root, store in self._selected(project):
            for h in store.search(query, top_k=top_k):
                hits.append({**h, "project": label, "file": self.file_path(root, h["path"]),
                             "path": f"{label}:{h['path']}"})
        hits.sort(key=lambda h: h.get("score", 0), reverse=True)
        return hits[:max(1, top_k)]

    def _first(self, project: Optional[str], fn: Callable[[KnowledgeStore], Any]) -> Tuple[Optional[str], Optional[str], Any, List[str]]:
        """
        Finds the first project that yields a result from the provided function, and collects
        all other projects that also yield a result.

        Args:
            project: The project name to restrict the search to.
            fn: A callable that takes a KnowledgeStore and returns a result (or None).

        Returns:
            A tuple containing: (first_label, first_root, first_result, list_of_also_found_labels).
        """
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
        """
        Splits a path string into a potential project identifier and the relative path.

        It checks for a pattern like 'project:path' where 'project' is a simple, non-absolute name.

        Args:
            path: The input path string.

        Returns:
            A tuple: (project_identifier, remaining_path).
        """
        path = str(path or "")
        if ":" in path and not os.path.isabs(path) and not path[1:3] == ":\\":
            head, rest = path.split(":", 1)
            if head and "/" not in head and "\\" not in head:
                return head, rest
        return None, path

    def _locate(self, path: str, project: Optional[str], fn: Callable[[KnowledgeStore, str], Any]):
        """
        Locates a path within the knowledge base, potentially resolving a project prefix.

        It first attempts to split the path into a project identifier and a relative path.
        If a valid project identifier is found, it uses that project (or the specified one)
        to execute the function on the relevant store.

        Args:
            path: The path string to locate.
            project: The project name to restrict the search to.
            fn: A callable that takes (KnowledgeStore, relative_path) and returns a result.

        Returns:
            The result from the first project that yields a non-None result, along with
            metadata about that project.
        """
        prefix, rel = self.split_path(path)
        if prefix and self.resolve_project(prefix):
            project = project or prefix
            path = rel
        return self._first(project, lambda s: fn(s, path))

    def neighbors(self, path: str, direction: str = "both", relation: Optional[str] = None,
                  sources: Optional[Iterable[str]] = None, project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Finds neighboring files in the dependency graph for a given path.

        This method delegates the neighbor search to the underlying KnowledgeStore(s)
        and aggregates results across multiple projects if necessary.

        Args:
            path: The path to the file whose neighbors are sought.
            direction: The direction of the dependency ('in', 'out', or 'both'). Defaults to "both".
            relation: The specific dependency relation to look for (e.g., 'calls', 'uses').
            sources: An iterable of specific sources to check.
            project: The project name to restrict the search to.

        Returns:
            A dictionary containing the neighbor information, including the project label
            and a list of other projects where the file appears ("also_in").
        """
        label, _, res, also = self._locate(path, project, lambda s, p: s.neighbors(p, direction=direction, relation=relation))
        if res is None:
            return None
        return {**res, "project": label, **({"also_in": also} if also else {})}

    def get_component(self, path: str, sources: Optional[Iterable[str]] = None,
                      project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Retrieves the detailed knowledge card for a specific file.

        This card summarizes the file's purpose, its defined symbols, dependencies,
        and external metadata.

        Args:
            path: The path to the file (can be prefixed with project label).
            sources: An iterable of specific sources to check.
            project: The project name to restrict the search to.

        Returns:
            A dictionary containing the component card, or None if the file is not found.
        """
        label, root, res, also = self._locate(path, project, lambda s, p: s.get_component(p))
        if res is None:
            return None
        return {**res, "project": label, "file": self.file_path(root, res["path"]),
                **({"also_in": also} if also else {})}

    def read_doc(self, path: str, section: Optional[str] = None, sources: Optional[Iterable[str]] = None,
                 project: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Reads the documentation associated with a file.

        If 'section' is provided, it returns the text of that specific section. Otherwise,
        it returns an overview of all available sections.

        Args:
            path: The path to the file (can be prefixed with project label).
            section: An optional string matching part of a section heading.
            sources: An iterable of specific sources to check.
            project: The project name to restrict the search to.

        Returns:
            A dictionary containing the documentation, or None if no documentation is found.
        """
        label, _, res, also = self._locate(path, project, lambda s, p: s.read_doc(p, section=section))
        if res is None:
            return None
        return {**res, "project": label, **({"also_in": also} if also else {})}

    def find_symbol(self, name: str, sources: Optional[Iterable[str]] = None, limit: int = 10,
                    project: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Searches across all loaded projects to find definitions for a given symbol name.

        Args:
            name: The name of the symbol (class, function, variable) to find.
            sources: An iterable of specific sources to check.
            limit: The maximum number of results to return per project (though the overall return is capped).
            project: The project name to restrict the search to.

        Returns:
            A list of dictionaries, each representing a match, enriched with project and file path.
        """
        out = []
        for label, root, store in self._selected(project):
            for m in store.find_symbol(name, limit=limit):
                out.append({**m, "project": label, "file": self.file_path(root, m["path"])})
        return out[:limit * 2]

    # Nothing is edited in this mode: the staleness hooks are no-ops.
    def resolve_key(self, path: str, sources: Optional[Iterable[str]] = None) -> Optional[str]:
        """
        Resolves a key path. In read-only mode, this always returns None.

        Args:
            path: The path string to resolve.
            sources: An iterable of specific sources to check.

        Returns:
            None, as this is a read-only view.
        """
        return None

    def is_stale(self, key: str) -> bool:
        """
        Checks if a specific key is stale. In read-only mode, this always returns False.

        Args:
            key: The key to check for staleness.

        Returns:
            False, as this is a read-only view.
        """
        return False

    def mark_stale(self, path: str) -> bool:
        """
        Marks a path as stale. In read-only mode, this always returns False.

        Args:
            path: The path to mark as stale.

        Returns:
            False, as this is a read-only view.
        """
        return False

    def stale_keys(self) -> List[str]:
        """
        Returns a list of keys marked as stale. In read-only mode, this is always empty.

        Returns:
            An empty list.
        """
        return []


class MultiKnowledgeTools(KnowledgeTools):
    """
    The knowledge tools of the knowledge agent: read-only, across all projects. A KnowledgeTools
    subclass, so it replaces the per-project category in the (shared) tool registry and back.
    """

    description = "Knowledge of all your projects: what each file does, symbols, dependencies and docs."

    def __init__(self, knowledge: MultiProjectKnowledge):
        """
        Initializes the MultiKnowledgeTools instance.

        Args:
            knowledge: The MultiProjectKnowledge instance providing the knowledge base.
        """
        super().__init__(knowledge)
        self.kb = knowledge

    def get_category_tools(self) -> List[Callable]:
        """
        Returns a list of all callable tools available in this category.

        Returns:
            A list of functions/methods.
        """
        return list(self.get_tools().values())

    def get_tools(self) -> Dict[str, Callable]:
        """
        Returns a dictionary mapping tool names to their corresponding callable methods.

        Returns:
            A dictionary of tool names to functions.
        """
        return {
            "list_projects": self.list_projects,
            "search_knowledge": self.search_knowledge,
            "get_component": self.get_component,
            "knowledge_neighbors": self.knowledge_neighbors,
            "find_symbol": self.find_symbol,
            "read_doc": self.read_doc,
        }

    def get_build_tools(self) -> Dict[str, Callable]:
        """
        Returns an empty dictionary as this tool set is read-only.

        Returns:
            An empty dictionary.
        """
        return {}

    # Called by the orchestrator before each step; the agent filters by project instead.
    def set_scope(self, sources: Optional[List[str]]) -> None:
        """
        Sets the scope of the tools to specific sources. This method is a no-op in this read-only context.

        Args:
            sources: A list of source paths to limit the scope to.
        """
        pass

    def set_llm(self, llm: Any) -> None:
        """
        Sets the language model instance. This method is a no-op in this read-only context.

        Args:
            llm: The language model object.
        """
        pass

    def _unknown(self, project: Any) -> Optional[Dict[str, Any]]:
        """
        Checks if a given project name is known to the knowledge base.

        Args:
            project: The project name or identifier to check.

        Returns:
            A dictionary indicating failure if the project is unknown, or None if it is known.
        """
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
            A dictionary containing the status and a list of project details.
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
            A dictionary containing the status, a list of results, and an optional note.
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
            A dictionary containing the component card, including its project label and any
            other projects where the file appears ("also_in").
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
            relation (string, optional): The specific dependency relation to check (e.g., 'calls').
            project (string, optional): Only this project (name from list_projects). Default: all projects.

        Returns:
            A dictionary containing the neighbor information, including the project label
            and a list of other projects where the file appears ("also_in").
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
            A dictionary containing the status and a list of matches, each detailing the symbol's location and description.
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
            A dictionary containing the documentation, or a failure dictionary if the file has no documentation.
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