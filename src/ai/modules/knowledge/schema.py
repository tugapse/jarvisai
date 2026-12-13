"""
The component knowledge contract.

One JSON document per source file, as produced by the ``code/extract-knowledge`` task
(assets/templates/user/task/code/extract-knowledge.md), and one symbol reference per source file
from the ``code/extract-symbols`` task. Validation is permissive: unknown fields are kept,
everything except ``component.source_path`` (or ``source_path`` and each symbol's ``name``) is optional.
"""

import json
import os
import re
from typing import Any, Dict, List

from pydantic import BaseModel, ConfigDict, Field, field_validator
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
    return LocaleService.get_instance().get(f"modules.knowledge.schema.{key}", **kwargs)


class _Loose(BaseModel):
    """
    A Pydantic model configuration that allows extra fields to be present in the data.
    """
    model_config = ConfigDict(extra="allow")


class ComponentInfo(_Loose):
    """
    Stores core information about a software component.
    """
    name: str = ""
    source_path: str
    doc_path: str = ""
    type: str = "module"

    @field_validator("source_path")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        """
        Ensures the component's source path is not empty or whitespace.

        Args:
            v: The source path string.

        Returns:
            The stripped source path string.

        Raises:
            ValueError: If the source path is empty.
        """
        if not v or not str(v).strip():
            raise ValueError(_t("error.component_source_path_required"))
        return str(v).strip()


class VectorInfo(_Loose):
    """
    Stores vector-based memory information for a component.
    """
    semantic_summary: str = ""


class GraphNode(_Loose):
    """
    Represents a node within a dependency graph.
    """
    id: str = ""
    label: str = ""
    name: str = ""
    signature: str = ""


class GraphEdge(_Loose):
    """
    Represents a directed edge (relationship) between two nodes in a graph.
    """
    source: str = ""
    target: str
    relation: str = "depends_on"


class ComponentMeta(_Loose):
    """
    Stores metadata about the component's operational environment and dependencies.
    """
    environment_variables: List[str] = Field(default_factory=list)
    external_dependencies: List[str] = Field(default_factory=list)
    has_side_effects: bool = False


class ComponentDoc(_Loose):
    """
    The complete documentation structure for a single component, combining metadata,
    vector memory, and graph structure.
    """
    component: ComponentInfo
    vector_memory: VectorInfo = Field(default_factory=VectorInfo)
    graph_nodes: List[GraphNode] = Field(default_factory=list)
    graph_edges: List[GraphEdge] = Field(default_factory=list)
    metadata: ComponentMeta = Field(default_factory=ComponentMeta)


class Symbol(_Loose):
    """
    One class/method/function of a file, as described by the ``code/extract-symbols`` task.
    """
    id: str = ""
    name: str
    label: str = ""
    parent: str = ""
    signature: str = ""
    description: str = ""
    params: Dict[str, Any] = Field(default_factory=dict)
    returns: str = ""
    raises: List[str] = Field(default_factory=list)
    side_effects: str = ""
    calls: List[str] = Field(default_factory=list)
    docstring_drift: str = ""

    @field_validator("name")
    @classmethod
    def _name_not_empty(cls, v: str) -> str:
        """
        Ensures the symbol's name is not empty or whitespace.

        Args:
            v: The symbol name string.

        Returns:
            The stripped symbol name string.

        Raises:
            ValueError: If the symbol name is empty.
        """
        if not v or not str(v).strip():
            raise ValueError(_t("error.symbol_name_required"))
        return str(v).strip()

    # Only the name is required: a field the model left null or wrote in a near type is kept
    # as best it can be, never a reason to throw the whole file away.
    @field_validator("id", "label", "parent", "signature", "description", "returns", "side_effects",
                     "docstring_drift", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        """
        Converts various input types for text fields into a standardized string representation.

        Args:
            v: The value from the input data.

        Returns:
            A string representation of the value.
        """
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            return " ".join(str(x) for x in v if x is not None)
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else str(v)

    @field_validator("raises", "calls", mode="before")
    @classmethod
    def _text_list(cls, v: Any) -> List[str]:
        """
        Converts various input types for list fields (raises/calls) into a list of strings.

        Args:
            v: The value from the input data.

        Returns:
            A list of strings.
        """
        if v is None or v == "":
            return []
        if isinstance(v, (list, tuple)):
            return [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v if x is not None]
        return [str(v)]

    @field_validator("params", mode="before")
    @classmethod
    def _params(cls, v: Any) -> Dict[str, Any]:
        """
        Parses various input formats for parameters into a standardized dictionary format.

        Args:
            v: The value from the input data, which can be a dict, list of dicts, or list of strings.

        Returns:
            A dictionary mapping parameter names to descriptions.
        """
        if isinstance(v, dict):
            return v
        if isinstance(v, (list, tuple)):   # ["path: the file", ...] or [{"name": .., "description": ..}]
            out: Dict[str, Any] = {}
            for item in v:
                if isinstance(item, dict) and item.get("name"):
                    out[str(item["name"])] = item.get("description", "")
                elif isinstance(item, str) and item.strip():
                    name, _, desc = item.partition(":")
                    out[name.strip()] = desc.strip()
            return out
        return {}


class SymbolsDoc(_Loose):
    """
    The symbol reference of one source file (``code/extract-symbols``).
    """
    source_path: str
    symbols: List[Symbol] = Field(default_factory=list)

    @field_validator("source_path")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        """
        Ensures the source path for symbol references is not empty or whitespace.

        Args:
            v: The source path string.

        Returns:
            The stripped source path string.

        Raises:
            ValueError: If the source path is empty.
        """
        if not v or not str(v).strip():
            raise ValueError(_t("error.source_path_required"))
        return str(v).strip()


def parse_symbols(data: Dict[str, Any]) -> SymbolsDoc:
    """
    Validates one symbols JSON document against the SymbolsDoc schema.

    Args:
        data: A dictionary containing the raw symbol data.

    Returns:
        A validated SymbolsDoc object.

    Raises:
        pydantic.ValidationError: If the input data does not conform to the schema.
    """
    return SymbolsDoc.model_validate(data)


def parse_component(data: Dict[str, Any]) -> ComponentDoc:
    """
    Validates one knowledge JSON document against the ComponentDoc schema.

    Args:
        data: A dictionary containing the raw component knowledge data.

    Returns:
        A validated ComponentDoc object.

    Raises:
        pydantic.ValidationError: If the input data does not conform to the schema.
    """
    return ComponentDoc.model_validate(data)


def looks_like_component(data: Any) -> bool:
    """
    Performs a cheap check to determine if a given JSON structure represents a component knowledge file.

    Args:
        data: The data structure to check.

    Returns:
        True if the data dictionary contains a 'component' key whose value is also a dictionary, False otherwise.
    """
    return isinstance(data, dict) and isinstance(data.get("component"), dict)


def looks_like_symbols(data: Any) -> bool:
    """
    Performs a cheap check to determine if a given JSON structure represents a symbol reference file.

    Args:
        data: The data structure to check.

    Returns:
        True if the data dictionary contains a 'source_path' string and a 'symbols' list, and does not contain a 'component' key, False otherwise.
    """
    return (isinstance(data, dict) and isinstance(data.get("symbols"), list)
            and isinstance(data.get("source_path"), str) and "component" not in data)


_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,6}$")


def file_key(path: str) -> str:
    """
    Normalizes a path to create a consistent key, preserving the file extension.

    This function is used to generate a key for files that share a base name but differ only by extension
    (e.g., 'card.component.html' vs 'card.component.ts').

    Args:
        path: The original file path string.

    Returns:
        A normalized path key string.
    """
    if not path:
        return ""
    p = str(path).strip().replace("\\", "/")
    p = p.split("#", 1)[0]
    if p.startswith("@ROOT"):
        p = p[len("@ROOT"):]
    while p.startswith("./"):
        p = p[2:]
    return re.sub(r"/+", "/", p).strip("/")


def path_key(path: str) -> str:
    """
    Normalizes a source or document path to a canonical key, stripping any file extension.

    This key is shared across code files, knowledge JSON, and documentation files that refer to the same logical entity.

    Args:
        path: The original file path string.

    Returns:
        The path key with the extension removed.
    """
    return _EXT_RE.sub("", file_key(path))


# Extensions that lose to code when a bare name (card.component) matches files that share it.
_NON_CODE_EXTS = {"html", "htm", "css", "scss", "sass", "less", "json", "md", "markdown", "svg",
                  "yaml", "yml", "txt", "xml"}


def code_first(key: str) -> tuple:
    """
    Generates a sorting tuple that prioritizes code files over markup, style, and data files
    when two files share the same base name.

    Args:
        key: The normalized path key string.

    Returns:
        A tuple used for sorting, where the first element indicates if the extension is non-code related.
    """
    ext = key.rsplit(".", 1)[-1].lower() if "." in key.rsplit("/", 1)[-1] else ""
    return (ext in _NON_CODE_EXTS, key)


def relative_key(path: str, root: str) -> str:
    """
    Calculates the path key of a given path relative to a specified root directory.

    Args:
        path: The path to be made relative.
        root: The base directory from which to calculate relativity.

    Returns:
        The path key of the path relative to the root, or the absolute path key if relativity fails.
    """
    try:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))
        if not rel.startswith(".."):
            return path_key(rel)
    except ValueError:
        pass
    return path_key(path)