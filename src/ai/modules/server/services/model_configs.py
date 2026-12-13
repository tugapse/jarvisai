"""Model config files for the web editor: read, validate, save, create and delete.

A model config is ``<key>.json`` under the user or the system models folder (``agents/lite`` is
``agents/lite.json``); the user one wins, as when a model is loaded. Every write goes to the user
folder: ``system/`` holds the shipped defaults and is rewritten from the templates on every start,
so saving a system config makes a user copy that overrides it, and deleting that copy brings the
default back. Unknown keys are kept as they are.

These are always this machine's files. A relay server keeps the ``jarvis`` client configs its CLI
uses; a Brain Server refuses them (it cannot load a client of itself), see ``validate``.
"""

import json
import os
import re
from typing import Any, List, Optional, Tuple
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Additional arguments for string formatting.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.model_configs.{key}", **kwargs)


SEGMENT_RE = re.compile(r"[a-z0-9][a-z0-9_.-]*")


class ModelConfigError(Exception):
    """
    Custom exception raised for errors during model configuration operations.

    Attributes:
        status (int): The corresponding HTTP status code.
        detail (Any): A message or a list of validation messages.
    """

    def __init__(self, status: int, detail: Any):
        super().__init__(str(detail))
        self.status, self.detail = status, detail


def _folders() -> List[Tuple[str, str]]:
    """
    Determines the search order for model configuration files.

    Returns:
        A list of tuples, where each tuple contains the source ('user' or 'system')
        and the corresponding folder path. The order reflects precedence (user first).
    """
    from ai.services.model_orchestrator import ModelOrchestrator
    user, system = ModelOrchestrator.config_folders()
    return [("user", user), ("system", system)]


def check_key(key: str) -> str:
    """
    Validates and normalizes a configuration key.

    A config key must be a lowercase path segment under the models folder, without the .json extension.

    Args:
        key: The raw configuration key string.

    Returns:
        The validated and normalized key string.

    Raises:
        ModelConfigError: If the key is invalid (e.g., contains '..' or absolute paths).
    """
    key = (key or "").strip().replace("\\", "/")
    if key.endswith(".json"):
        key = key[:-len(".json")]
    segments = key.split("/")
    if not key or not all(SEGMENT_RE.fullmatch(s) and s != ".." for s in segments):
        raise ModelConfigError(400, _t("error.model_name_invalid"))
    return key


def _path(folder: str, key: str) -> str:
    """
    Constructs the full file path for a given folder and configuration key.

    Args:
        folder: The base directory ('user' or 'system').
        key: The validated configuration key.

    Returns:
        The full path to the JSON file.
    """
    return os.path.join(folder, *key.split("/")) + ".json"


def locate(key: str) -> Optional[Tuple[str, str]]:
    """
    Locates an existing configuration file.

    It searches the user folder first, then the system folder.

    Args:
        key: The configuration key to locate.

    Returns:
        A tuple (source, path) if found, where source is 'user' or 'system'.
        Returns None if the file does not exist in either location.
    """
    key = check_key(key)
    for source, folder in _folders():
        path = _path(folder, key)
        if os.path.isfile(path):
            return source, path
    return None


def has_default(key: str) -> bool:
    """
    Checks if a default configuration file exists in the system folder for the given key.

    Args:
        key: The configuration key.

    Returns:
        True if the system default file exists, False otherwise.
    """
    return os.path.isfile(_path(dict(_folders())["system"], check_key(key)))


def source_of(path: str) -> str:
    """
    Determines whether a given configuration file resides in the user or system folder.

    Args:
        path: The full path to the configuration file.

    Returns:
        The source string: "user" or "system".
    """
    user = os.path.realpath(dict(_folders())["user"])
    return "user" if os.path.realpath(path).startswith(user + os.sep) else "system"


def read(key: str) -> dict:
    """
    Reads and returns the content of a configuration file.

    The returned dictionary includes metadata about the configuration.

    Args:
        key: The configuration key.

    Returns:
        A dictionary containing 'key', 'source', 'has_default', and 'content'.

    Raises:
        ModelConfigError: If the model is not found (404), or if reading/parsing fails (500).
    """
    key = check_key(key)
    found = locate(key)
    if found is None:
        raise ModelConfigError(404, _t("error.model_not_found", key=key))
    source, path = found
    try:
        with open(path, encoding="utf-8") as f:
            content = json.load(f)
    except (OSError, ValueError) as e:
        raise ModelConfigError(500, _t("error.model_read_failed", key=key, e=e))
    return {"key": key, "source": source, "has_default": source == "user" and has_default(key),
            "content": content}


def validate(content: Any, client_configs: bool = False) -> List[str]:
    """
    Validates the structure and values within a configuration dictionary.

    Args:
        content: The configuration content (expected to be a dictionary).
        client_configs: Flag indicating if the configuration belongs to a client (used for specific checks).

    Returns:
        A list of warning messages if validation passes but non-critical issues exist.

    Raises:
        ModelConfigError: If critical validation errors are found (400).
    """
    if not isinstance(content, dict):
        raise ModelConfigError(400, [_t("error.config_not_json")])
    errors: List[str] = []
    warnings: List[str] = []
    model_type = content.get("model_type")
    if not isinstance(model_type, str) or not model_type.strip():
        errors.append(_t("error.model_type_missing"))
    if "model_name" in content and not isinstance(content["model_name"], str):
        errors.append(_t("error.model_name_invalid_type"))
    if "model_properties" in content and not isinstance(content["model_properties"], dict):
        errors.append(_t("error.model_properties_invalid_type"))
    else:
        properties = content.get("model_properties") or {}
        for name in ("n_ctx", "max_new_tokens", "n_gpu_layers"):
            value = properties.get(name)
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
                errors.append(_t("error.property_not_integer", name=name))
        for name in ("temperature", "top_p", "presence_penalty", "frequency_penalty"):
            value = properties.get(name)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
                errors.append(_t("error.property_not_number", name=name))
        if str(model_type).lower() == "jarvis":
            if not client_configs:
                errors.append(_t("error.jarvis_config_on_brain_server"))
            elif not properties.get("base_url"):
                warnings.append(_t("warn.jarvis_missing_base_url"))
    if errors:
        raise ModelConfigError(400, errors)
    return warnings


def _write(path: str, content: dict) -> None:
    """
    Writes content to a specified path safely using a temporary file swap.

    Args:
        path: The target file path.
        content: The dictionary content to write.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)  # never leaves a half-written config


def save(key: str, content: Any, client_configs: bool = False) -> dict:
    """
    Saves an existing configuration to the user folder, creating an override copy.

    If the key already exists, this saves the provided content into the user's copy,
    which takes precedence over the system default.

    Args:
        key: The configuration key.
        content: The content dictionary to save.
        client_configs: Flag indicating if the configuration belongs to a client.

    Returns:
        A dictionary containing metadata about the saved configuration.

    Raises:
        ModelConfigError: If the model key does not exist in either system or user folders (404).
    """
    key = check_key(key)
    if locate(key) is None:
        raise ModelConfigError(404, _t("error.model_not_found", key=key))
    warnings = validate(content, client_configs)
    _write(_path(dict(_folders())["user"], key), content)
    return {"key": key, "source": "user", "has_default": has_default(key), "warnings": warnings}


def create(key: str, content: Any, client_configs: bool = False) -> dict:
    """
    Creates a new configuration file exclusively in the user folder.

    Args:
        key: The configuration key to create.
        content: The content dictionary for the new configuration.
        client_configs: Flag indicating if the configuration belongs to a client.

    Returns:
        A dictionary containing metadata about the newly created configuration.

    Raises:
        ModelConfigError: If a configuration with the same key already exists in either folder (409).
    """
    key = check_key(key)
    if locate(key) is not None:
        raise ModelConfigError(409, _t("error.model_already_exists", key=key))
    warnings = validate(content, client_configs)
    _write(_path(dict(_folders())["user"], key), content)
    return {"key": key, "source": "user", "has_default": False, "warnings": warnings}


def delete(key: str) -> dict:
    """
    Deletes the user-specific copy of a configuration file.

    If the deleted file was the only copy, the system default will reappear on the next startup.

    Args:
        key: The configuration key to delete.

    Returns:
        A dictionary containing metadata about the deletion, including whether the default was reverted.

    Raises:
        ModelConfigError: If the model is not found (404), or if the model only exists in the system folder (409).
    """
    key = check_key(key)
    found = locate(key)
    if found is None:
        raise ModelConfigError(404, _t("error.model_not_found", key=key))
    source, path = found
    if source == "system":
        raise ModelConfigError(409, _t("error.system_model_cannot_be_deleted", key=key))
    os.remove(path)
    return {"key": key, "source": source, "reverted": has_default(key)}