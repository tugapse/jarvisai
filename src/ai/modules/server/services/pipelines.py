"""Pipeline files for the web editor: read, validate, save, create and delete.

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
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        str: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.pipelines.{key}", **kwargs)


NAME_RE = re.compile(r"[A-Za-z0-9_-]+")
SPECIAL_TARGETS = {"USER", "STOP", "DONE"}


class PipelineError(Exception):
    """
    Custom exception raised when pipeline operations fail.

    Attributes:
        status (int): The corresponding HTTP status code.
        detail (Any): A message or a list of validation messages.
    """

    def __init__(self, status: int, detail: Any):
        super().__init__(str(detail))
        self.status, self.detail = status, detail


def _folders() -> List[Tuple[str, str]]:
    """
    Retrieves the paths for the user and system pipeline directories.

    Returns:
        List[Tuple[str, str]]: A list where each tuple contains (source_name, path).
    """
    directory = DirectoryManager()
    return [("user", directory.get_user_pipelines_directory()),
            ("system", directory.get_system_pipelines_directory())]


def _check_name(name: str) -> str:
    """
    Validates that the provided pipeline name matches the allowed naming convention.

    Args:
        name: The pipeline name to check.

    Returns:
        str: The validated pipeline name.

    Raises:
        PipelineError: If the name does not match the required pattern.
    """
    if not NAME_RE.fullmatch(name or ""):
        raise PipelineError(400, _t("error.pipeline_name_invalid"))
    return name


def locate(name: str) -> Optional[Tuple[str, str]]:
    """
    Locates an existing pipeline file, prioritizing the user's copy over the system default.

    Args:
        name: The name of the pipeline to locate.

    Returns:
        Optional[Tuple[str, str]]: A tuple containing (source, path) if found, otherwise None.
    """
    _check_name(name)
    for source, folder in _folders():
        path = os.path.join(folder, f"{name}.json")
        if os.path.isfile(path):
            return source, path
    return None


def _has_default(name: str) -> bool:
    """
    Checks if a system default copy of a pipeline exists.

    Args:
        name: The name of the pipeline.

    Returns:
        bool: True if the system default file exists, False otherwise.
    """
    return os.path.isfile(os.path.join(dict(_folders())["system"], f"{name}.json"))


def read(name: str) -> dict:
    """
    Reads the content of a pipeline, determining if it is a user override of a system default.

    Args:
        name: The name of the pipeline to read.

    Returns:
        dict: A dictionary containing the pipeline's name, source, whether it has a system default, and its content.

    Raises:
        PipelineError: If the pipeline is not found (404), or if reading/parsing fails (500).
    """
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
    Validates the structure and content of a pipeline definition against defined rules.

    Args:
        content: The pipeline content (expected to be a dictionary).
        known_tools: An optional set of tool names known to the system for validation.

    Returns:
        List[str]: A list of warnings regarding unknown tools.

    Raises:
        PipelineError: If any critical validation errors are found (HTTP 400).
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
        """Checks if the response_format field in a holder dictionary is valid."""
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
    """
    Writes pipeline content to a specified path using a temporary file for atomic updates.

    Args:
        path: The full path where the pipeline should be saved.
        content: The dictionary content to write.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)  # never leaves a half-written pipeline


def save(name: str, content: Any, known_tools: Optional[set]) -> dict:
    """
    Saves an existing pipeline definition to the user's pipeline folder, creating an override.

    Args:
        name: The name of the pipeline to save.
        content: The pipeline content dictionary.
        known_tools: Optional set of known tools for validation.

    Returns:
        dict: A summary of the saved pipeline, including source and warnings.

    Raises:
        PipelineError: If the pipeline does not exist (404).
    """
    if locate(name) is None:
        raise PipelineError(404, _t("error.pipeline_not_found", name=name))
    warnings = validate(content, known_tools)
    _write(os.path.join(dict(_folders())["user"], f"{name}.json"), content)
    return {"name": name, "source": "user", "has_default": _has_default(name), "warnings": warnings}


def create(name: str, content: Any, known_tools: Optional[set]) -> dict:
    """
    Creates a new pipeline in the user's pipeline folder.

    Args:
        name: The name for the new pipeline.
        content: The pipeline content dictionary.
        known_tools: Optional set of known tools for validation.

    Returns:
        dict: A summary of the newly created pipeline, including warnings.

    Raises:
        PipelineError: If a pipeline with that name already exists anywhere (409).
    """
    if locate(name) is not None:
        raise PipelineError(409, _t("error.pipeline_already_exists", name=name))
    warnings = validate(content, known_tools)
    folder = dict(_folders())["user"]
    _write(os.path.join(folder, f"{name}.json"), content)
    return {"name": name, "source": "user", "warnings": warnings}


def delete(name: str) -> dict:
    """
    Deletes the user-specific copy of a pipeline.

    Args:
        name: The name of the pipeline to delete.

    Returns:
        dict: A summary of the deletion, including whether the system default is reverted.

    Raises:
        PipelineError: If the pipeline is not found (404), if it only exists in the system folder (409),
        or if the 'default' pipeline is being deleted and has no user override (409).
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
    Inspects loaded modules to identify those providing knowledge or memory tools.

    Args:
        modules: The object containing loaded modules.

    Returns:
        List[tuple]: A list of tuples, where each tuple contains (module_instance, tools_dict).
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
    """
    Aggregates and lists all available tools from active modules, user definitions, and system tools.

    Args:
        modules: The object containing loaded modules.
        hil_tools: A list of tool names requiring High-level Interaction (HIL) approval.
        totp_tools: A set of tool names requiring Two-of-Three-Party (TOTP) approval.

    Returns:
        List[dict]: A list of dictionaries, each describing an available tool, its description, category, and required permissions.
    """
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