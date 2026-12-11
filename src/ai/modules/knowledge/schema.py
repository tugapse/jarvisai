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
    return LocaleService.get_instance().get(f"modules.knowledge.schema.{key}", **kwargs)


class _Loose(BaseModel):
    model_config = ConfigDict(extra="allow")


class ComponentInfo(_Loose):
    name: str = ""
    source_path: str
    doc_path: str = ""
    type: str = "module"

    @field_validator("source_path")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v or not str(v).strip():
            raise ValueError(_t("error.component_source_path_required"))
        return str(v).strip()


class VectorInfo(_Loose):
    semantic_summary: str = ""


class GraphNode(_Loose):
    id: str = ""
    label: str = ""
    name: str = ""
    signature: str = ""


class GraphEdge(_Loose):
    source: str = ""
    target: str
    relation: str = "depends_on"


class ComponentMeta(_Loose):
    environment_variables: List[str] = Field(default_factory=list)
    external_dependencies: List[str] = Field(default_factory=list)
    has_side_effects: bool = False


class ComponentDoc(_Loose):
    component: ComponentInfo
    vector_memory: VectorInfo = Field(default_factory=VectorInfo)
    graph_nodes: List[GraphNode] = Field(default_factory=list)
    graph_edges: List[GraphEdge] = Field(default_factory=list)
    metadata: ComponentMeta = Field(default_factory=ComponentMeta)


class Symbol(_Loose):
    """One class/method/function of a file, as described by the ``code/extract-symbols`` task."""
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
        if not v or not str(v).strip():
            raise ValueError(_t("error.symbol_name_required"))
        return str(v).strip()

    # Only the name is required: a field the model left null or wrote in a near type is kept
    # as best it can be, never a reason to throw the whole file away.
    @field_validator("id", "label", "parent", "signature", "description", "returns", "side_effects",
                     "docstring_drift", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            return " ".join(str(x) for x in v if x is not None)
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else str(v)

    @field_validator("raises", "calls", mode="before")
    @classmethod
    def _text_list(cls, v: Any) -> List[str]:
        if v is None or v == "":
            return []
        if isinstance(v, (list, tuple)):
            return [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in v if x is not None]
        return [str(v)]

    @field_validator("params", mode="before")
    @classmethod
    def _params(cls, v: Any) -> Dict[str, Any]:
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
    """The symbol reference of one source file (``code/extract-symbols``)."""
    source_path: str
    symbols: List[Symbol] = Field(default_factory=list)

    @field_validator("source_path")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v or not str(v).strip():
            raise ValueError(_t("error.source_path_required"))
        return str(v).strip()


def parse_symbols(data: Dict[str, Any]) -> SymbolsDoc:
    """Validates one symbols JSON document. Raises pydantic.ValidationError when invalid."""
    return SymbolsDoc.model_validate(data)


def parse_component(data: Dict[str, Any]) -> ComponentDoc:
    """Validates one knowledge JSON document. Raises pydantic.ValidationError when invalid."""
    return ComponentDoc.model_validate(data)


def looks_like_component(data: Any) -> bool:
    """Cheap check used to tell knowledge JSON apart from other JSON files."""
    return isinstance(data, dict) and isinstance(data.get("component"), dict)


def looks_like_symbols(data: Any) -> bool:
    """Cheap check for symbol JSON (extract-symbols): a source_path and a symbols list, no component."""
    return (isinstance(data, dict) and isinstance(data.get("symbols"), list)
            and isinstance(data.get("source_path"), str) and "component" not in data)


_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,6}$")


def file_key(path: str) -> str:
    """
    Normalizes a path like path_key but keeps the extension: 'ai/web/card.component.html'.

    Used for files that share a name without extension (card.component.ts / .html): each keeps
    its full name as its key.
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
    Normalizes a source/doc path to the key shared by code, knowledge JSON and docs.

    '/ai/agents/memory_manager.py', 'ai/agents/memory_manager.md' and
    'ai\\agents\\memory_manager' all become 'ai/agents/memory_manager'.
    """
    return _EXT_RE.sub("", file_key(path))


# Extensions that lose to code when a bare name (card.component) matches files that share it.
_NON_CODE_EXTS = {"html", "htm", "css", "scss", "sass", "less", "json", "md", "markdown", "svg",
                  "yaml", "yml", "txt", "xml"}


def code_first(key: str) -> tuple:
    """Sort key putting code files before markup, styles and data among files that share a name."""
    ext = key.rsplit(".", 1)[-1].lower() if "." in key.rsplit("/", 1)[-1] else ""
    return (ext in _NON_CODE_EXTS, key)


def relative_key(path: str, root: str) -> str:
    """path_key of ``path`` relative to ``root`` (when it lives under it)."""
    try:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))
        if not rel.startswith(".."):
            return path_key(rel)
    except ValueError:
        pass
    return path_key(path)
