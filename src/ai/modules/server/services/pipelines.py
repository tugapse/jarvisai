"""
Pipeline files for the web editor: read, validate, save, create and delete.

A pipeline is ``<name>.json`` in the user or the system pipelines folder (the user one wins, as
when a run loads it). Every write goes to the user folder: ``system/`` holds the shipped defaults
and is rewritten from the templates on every start, so saving a system pipeline makes a user copy
that overrides it, and deleting that copy brings the default back. Unknown keys are kept as they are.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.pipelines.{key}", **kwargs)


NAME_RE = re.compile(r"[A-Za-z0-9_-]+")
SPECIAL_TARGETS = {"USER", "STOP", "DONE"}


class PipelineError(Exception):
    """``status`` is the HTTP code; ``detail`` a message or a list of validation messages."""

    def __init__(self, status: int, detail: Any):
        super().__init__(str(detail))
        self.status, self.detail = status, detail


def _folders() -> List[Tuple[str, str]]:
    directory = DirectoryManager()
    return [("user", directory.get_user_pipelines_directory()),
            ("system", directory.get_system_pipelines_directory())]


def _check_name(name: str) -> str:
    if not NAME_RE.fullmatch(name or ""):
        raise PipelineError(400, _t("error.pipeline_name_invalid"))
    return name


def locate(name: str) -> Optional[Tuple[str, str]]:
    """``(source, path)`` of an existing pipeline, user folder first, or None."""
    _check_name(name)
    for source, folder in _folders():
        path = os.path.join(folder, f"{name}.json")
        if os.path.isfile(path):
            return source, path
    return None


def _has_default(name: str) -> bool:
    return os.path.isfile(os.path.join(dict(_folders())["system"], f"{name}.json"))


def read(name: str) -> dict:
    """``{name, source, has_default, content}``: has_default when a system copy is under a user one."""
    found = locate(name)
    if found is None:
        raise PipelineError(404, _t("error.pipeline_not_found", name=name))
    source, path = found
    try:
        with open(path, encoding="utf-8") as f:
            content = json.load(f)
    except (OSError, ValueError) as e:
        raise PipelineError(500, _t("error.pipeline_read_failed", name=name, e=e))
    return {"name": name, "source": source, "has_default": source == "user" and _has_default(name),
            "content": content}


def validate(content: Any, known_tools: Optional[set]) -> List[str]:
    """
    Problems that would stop the pipeline from running.

    Raises:
        PipelineError: 400 with the list of problems.

    Returns:
        Warnings: tools no active module provides (they may come from a module that is off).
    """
    errors: List[str] = []
    warnings: List[str] = []
    if not isinstance(content, dict):
        raise PipelineError(400, [_t("error.invalid_json")])
    agents = content.get("agents")
    if not isinstance(agents, dict) or not agents:
        raise PipelineError(400, [_t("error.agents_missing")])

    if content.get("entry_point") not in agents:
        errors.append(_t("error.entry_point_invalid", agents=', '.join(agents)))
    if "max_iterations" in content:
        value = content["max_iterations"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            errors.append(_t("error.max_iterations_invalid"))
    for key in ("name", "description"):
        if key in content and not isinstance(content[key], str):
            errors.append(_t("error.field_must_be_text", key=key))
    from ai.agents.response_format import FORMATS

    def check_format(holder: dict, where: str) -> None:
        if "response_format" in holder and str(holder["response_format"]).strip().lower() not in FORMATS:
            errors.append(_t("error.response_format_invalid", where=where, FORMATS=', '.join(FORMATS)))

    check_format(content, "")
    if "tool_categories" in content and not isinstance(content["tool_categories"], bool):
        errors.append(_t("error.tool_categories_invalid"))

    targets = set(agents) | SPECIAL_TARGETS
    for agent_name, agent in agents.items():
        where = _t("error.agent_name_invalid", agent_name=agent_name)
        if not NAME_RE.fullmatch(agent_name):
            errors.append(_t("error.agent_name_format_invalid", where=where))
        if not isinstance(agent, dict):
            errors.append(_t("error.agent_not_object", where=where))
            continue

        prompt_file = agent.get("prompt_file")
        if not isinstance(prompt_file, str) or not prompt_file.strip():
            errors.append(_t("error.prompt_file_missing", where=where))
        elif os.path.isabs(prompt_file) or ".." in prompt_file.replace("\\", "/").split("/"):
            errors.append(_t("error.prompt_file_path_invalid", where=where))
        elif not DirectoryManager().resolve_prompt_file(prompt_file):
            errors.append(_t("error.prompt_file_not_found", where=where, prompt_file=prompt_file))

        check_format(agent, f"{where}: ")

        tools = agent.get("tools", [])
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            errors.append(_t("error.tools_not_list", where=where))
        elif known_tools is not None:
            unknown = [t for t in tools if t not in known_tools]
            if unknown:
                warnings.append(_t("warn.unknown_tools", where=where, unknown=', '.join(unknown)))

        allowed = agent.get("allowed_targets")
        if allowed is not None:
            if not isinstance(allowed, list) or not all(isinstance(t, str) for t in allowed):
                errors.append(_t("error.allowed_targets_not_list", where=where))
            else:
                bad = [t for t in allowed if t not in targets]
                if bad:
                    errors.append(_t("error.unknown_targets", where=where, bad=', '.join(bad)))

    if errors:
        raise PipelineError(400, errors)
    return warnings


def _write(path: str, content: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)  # never leaves a half-written pipeline


def save(name: str, content: Any, known_tools: Optional[set]) -> dict:
    """Saves an existing pipeline to the user folder (a system one gets a user copy that overrides it)."""
    if locate(name) is None:
        raise PipelineError(404, _t("error.pipeline_not_found", name=name))
    warnings = validate(content, known_tools)
    _write(os.path.join(dict(_folders())["user"], f"{name}.json"), content)
    return {"name": name, "source": "user", "has_default": _has_default(name), "warnings": warnings}


def create(name: str, content: Any, known_tools: Optional[set]) -> dict:
    """Creates a pipeline in the user folder; 409 when one with that name exists anywhere."""
    if locate(name) is not None:
        raise PipelineError(409, _t("error.pipeline_already_exists", name=name))
    warnings = validate(content, known_tools)
    folder = dict(_folders())["user"]
    _write(os.path.join(folder, f"{name}.json"), content)
    return {"name": name, "source": "user", "warnings": warnings}


def delete(name: str) -> dict:
    """
    Deletes the user copy of a pipeline: ``{name, source, reverted}``, reverted when a system
    default applies again. 409 for a pipeline that only exists in the system folder (it would come
    back on the next start), and for the user's only ``default``.
    """
    found = locate(name)
    if found is None:
        raise PipelineError(404, _t("error.pipeline_not_found", name=name))
    source, path = found
    if source == "system":
        raise PipelineError(409, _t("error.system_pipeline_cannot_be_deleted", name=name))
    reverted = _has_default(name)
    if name == "default" and not reverted:
        raise PipelineError(409, _t("error.default_pipeline_cannot_be_deleted"))
    os.remove(path)
    return {"name": name, "source": source, "reverted": reverted}


def _module_categories(modules) -> List[tuple]:
    """
    ``(category, {tool_name: callable})`` of the modules that register their tools when a run starts
    instead of being tool modules: knowledge (every tool it can offer, even before a source is
    loaded, plus the knowledge agent's list_projects) and long-term memory. Only for active modules.
    """
    if modules is None or not hasattr(modules, "__getitem__"):
        return []
    found = []
    try:
        knowledge_on = modules["knowledge"] is not None
        memory_on = modules["vector_memory"] is not None
    except Exception:
        return []
    if knowledge_on:
        from ai.modules.knowledge.multi import MultiKnowledgeTools
        from ai.tools.knowledge.tools import KnowledgeTools
        knowledge = KnowledgeTools(None)
        tools = {**knowledge.get_build_tools(), **knowledge.get_tools(),
                 "list_projects": MultiKnowledgeTools(None).list_projects}
        found.append((knowledge, tools))
    if memory_on:
        from ai.tools.memory.tools import MemoryTools
        memory = MemoryTools(None)
        found.append((memory, memory.get_tools()))
    return found


def list_tools(modules, hil_tools: List[str], totp_tools: set) -> List[dict]:
    """Tools a pipeline can give its agents (active modules and user tools), sorted by name."""
    from ai.tools.tool_loader import load_and_register_user_tools
    from ai.tools.tool_registry import ToolRegistry

    from ai.tools.base import tool_requires_approval

    found: Dict[str, Any] = {}
    categories: Dict[str, str] = {}
    declared_hil = set()
    if modules is not None and hasattr(modules, "tool_categories"):
        for category in modules.tool_categories():
            for fn in category.get_category_tools():
                found[fn.__name__] = fn
                categories[fn.__name__] = category.name
                if tool_requires_approval(fn, category):
                    declared_hil.add(fn.__name__)
    elif modules is not None and hasattr(modules, "tool_functions"):
        found.update(modules.tool_functions())
    for category, tools in _module_categories(modules):
        for name, fn in tools.items():
            found.setdefault(name, fn)
            categories.setdefault(name, category.name)
            if tool_requires_approval(fn, category):
                declared_hil.add(name)
    registry = ToolRegistry()
    load_and_register_user_tools(registry, DirectoryManager().get_user_tools_directory())
    for name, ref in registry.get_all_tools().items():
        found.setdefault(name, ref)
        categories.setdefault(name, registry.category_of(name) or "")
        if registry.requires_approval(name):
            declared_hil.add(name)

    tools = []
    for name in sorted(found):
        try:
            description = ToolRegistry.parse_docstring_to_schema(name, found[name]).get("description", "")
        except Exception:
            description = ""
        tools.append({"name": name, "description": description, "category": categories.get(name, ""),
                      "needs_permission": name in hil_tools or name in declared_hil or tool_requires_approval(found[name]), "needs_totp": name in totp_tools})
    return tools
