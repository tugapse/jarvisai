"""Per-project knowledge registry.

Remembers, for each project folder, which knowledge sources it uses and how its knowledge is
built, so `--knowledge` only has to be passed once:

    <root>/system/knowledge/projects.json
    {"/abs/project": {"sources": [{"id", "path", "kind"}], "build": {...}, "updated_at": ...}}
"""

import hashlib
import json
import os
import re
import threading
import time
from typing import Any, Dict, Iterable, List, Optional

import ai.functions as func
from ai.modules.knowledge.sources import SourceSpec
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.knowledge.registry.{key}", **kwargs)


_LOCK = threading.RLock()


def default_registry_path() -> str:
    """
    Determines the default file path for the knowledge registry.

    It attempts to find the root directory via `func.get_root_directory()`,
    falling back to "~/Ai" if that fails.

    Returns:
        The default path string for projects.json.
    """
    try:
        root = func.get_root_directory()
    except Exception:
        root = os.path.expanduser("~/Ai")
    return os.path.join(root, "system", "knowledge", "projects.json")


def project_key(project: str) -> str:
    """
    Generates a canonical, absolute path key for a given project identifier.

    Args:
        project: The project identifier (e.g., a relative path or name).

    Returns:
        The normalized, absolute path string used as the dictionary key.
    """
    return os.path.normpath(os.path.abspath(os.path.expanduser(project)))


def project_slug(project: str) -> str:
    """
    Generates a unique, filesystem-safe slug for a project's generated knowledge folder.

    The slug format is '<name>-<hash8>'.

    Args:
        project: The project identifier.

    Returns:
        A unique string suitable for a directory name.
    """
    key = project_key(project)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", os.path.basename(key) or "project").strip("-") or "project"
    return f"{name}-{hashlib.sha1(key.encode()).hexdigest()[:8]}"


class KnowledgeRegistry:
    """
    Manages the persistent storage and retrieval of project knowledge configurations.

    This registry uses a JSON file backed by an atomic write mechanism (temp file + replace)
    to ensure thread safety and data integrity during updates.
    """

    def __init__(self, path: Optional[str] = None):
        """
        Initializes the KnowledgeRegistry.

        Args:
            path: Optional path to the registry JSON file. If None, the default
                  system path is used.
        """
        self.path = path or default_registry_path()

    # ------------------------------------------------------------------ io
    def _load(self) -> Dict[str, Any]:
        """
        Loads the entire registry data from the configured JSON file.

        Returns:
            A dictionary containing all project configurations, or an empty
            dictionary if the file is not found or an error occurs.
        """
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception as e:
            func.error(f"Knowledge registry unreadable ({self.path}): {e}")
            return {}

    def _save(self, data: Dict[str, Any]) -> None:
        """
        Atomically saves the registry data to the configured JSON file.

        This is achieved by writing to a temporary file and then using os.replace
        to swap it into place, ensuring atomicity.

        Args:
            data: The dictionary containing the current registry state to save.
        """
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = _t("error.knowledge_registry_unreadable", path=self.path, os=os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

    def _update(self, project: str, fn) -> Dict[str, Any]:
        """
        Atomically loads, modifies, and saves the entry for a specific project.

        Args:
            project: The project identifier.
            fn: A callable function that takes the current project entry dictionary
                and modifies it in place.

        Returns:
            The updated project entry dictionary.
        """
        key = project_key(project)
        with _LOCK:
            data = self._load()
            entry = data.get(key) or {"sources": [], "build": {}}
            fn(entry)
            entry["updated_at"] = time.time()
            data[key] = entry
            self._save(data)
            return entry

    # ------------------------------------------------------------------ reads
    def projects(self) -> Dict[str, Any]:
        """
        Retrieves the entire registry containing all known projects.

        Returns:
            A dictionary mapping project keys to their configuration data.
        """
        with _LOCK:
            return self._load()

    def get(self, project: str) -> Dict[str, Any]:
        """
        Retrieves the configuration for a specific project.

        Args:
            project: The project identifier.

        Returns:
            The project configuration dictionary, or a default empty structure
            if the project is not found.
        """
        return self.projects().get(project_key(project)) or {"sources": [], "build": {}}

    def sources(self, project: str) -> List[SourceSpec]:
        """
        Retrieves the list of registered knowledge sources for a project, converting
        raw dictionary entries into SourceSpec objects.

        Args:
            project: The project identifier.

        Returns:
            A list of SourceSpec objects representing the project's sources.
        """
        out = []
        for s in self.get(project).get("sources", []):
            if isinstance(s, dict) and s.get("path"):
                out.append(SourceSpec(id=str(s.get("id") or os.path.basename(s["path"])), path=s["path"],
                                      kind=str(s.get("kind") or "auto")))
        return out

    def build_config(self, project: str) -> Dict[str, Any]:
        """
        Retrieves the current build configuration dictionary for a project.

        Args:
            project: The project identifier.

        Returns:
            A copy of the project's build configuration dictionary.
        """
        return dict(self.get(project).get("build") or {})

    # ------------------------------------------------------------------ writes
    def add_sources(self, project: str, specs: Iterable[SourceSpec]) -> None:
        """
        Registers or updates the knowledge sources for a project.

        If a source path already exists, it is updated in place. If a source with the
        same ID but a different path is provided, it is replaced. Sources starting
        with "memory://" are ignored.

        Args:
            project: The project identifier.
            specs: An iterable collection of SourceSpec objects to add/update.
        """
        specs = [s for s in specs if s and s.path and not s.path.startswith("memory://")]
        if not specs:
            return

        def apply(entry):
            current = [s for s in entry.get("sources", []) if isinstance(s, dict)]
            for spec in specs:
                current = [s for s in current if s.get("path") != spec.path and s.get("id") != spec.id]
                current.append({"id": spec.id, "path": spec.path, "kind": spec.kind})
            entry["sources"] = current

        self._update(project, apply)

    def remove_source(self, project: str, source_id: str) -> bool:
        """
        Removes a specific knowledge source from a project's registry.

        Args:
            project: The project identifier.
            source_id: The unique ID of the source to remove.

        Returns:
            True if at least one source was removed, False otherwise.
        """
        removed = {"n": 0}

        def apply(entry):
            before = entry.get("sources", [])
            entry["sources"] = [s for s in before if s.get("id") != source_id]
            removed["n"] = len(before) - len(entry["sources"])

        self._update(project, apply)
        return removed["n"] > 0

    def set_build_config(self, project: str, **values: Any) -> Dict[str, Any]:
        """
        Sets or updates specific values within the project's build configuration.

        Args:
            project: The project identifier.
            **values: Keyword arguments representing configuration keys and their values.
                      Values set to None are ignored.

        Returns:
            A dictionary containing the resulting build configuration after the update.
        """
        def apply(entry):
            build = dict(entry.get("build") or {})
            build.update({k: v for k, v in values.items() if v is not None})
            entry["build"] = build

        return self._update(project, apply).get("build", {})