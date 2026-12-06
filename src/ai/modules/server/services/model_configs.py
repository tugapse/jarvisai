"""
Model config files for the web editor: read, validate, save, create and delete.

A model config is ``<key>.json`` under the user or the system models folder (``agents/lite`` is
``agents/lite.json``); the user one wins, as when a model is loaded. Every write goes to the user
folder: ``system/`` holds the shipped defaults and is rewritten from the templates on every start,
so saving a system config makes a user copy that overrides it, and deleting that copy brings the
default back. Unknown keys are kept as they are.

A relay server has no models of its own: its routes forward these calls to its Brain Server
(see ``routers/model_configs.py``).
"""

import json
import os
import re
from typing import Any, List, Optional, Tuple

SEGMENT_RE = re.compile(r"[a-z0-9][a-z0-9_.-]*")


class ModelConfigError(Exception):
    """``status`` is the HTTP code; ``detail`` a message or a list of validation messages."""

    def __init__(self, status: int, detail: Any):
        super().__init__(str(detail))
        self.status, self.detail = status, detail


def _folders() -> List[Tuple[str, str]]:
    """``(source, folder)``: the same folders, in the same order, a model load looks in."""
    from ai.services.model_orchestrator import ModelOrchestrator
    user, system = ModelOrchestrator.config_folders()
    return [("user", user), ("system", system)]


def check_key(key: str) -> str:
    """
    A config key: lowercase path segments under the models folder, without ``.json``.

    Raises:
        ModelConfigError: 400 for anything else (including '..' and absolute paths).
    """
    key = (key or "").strip().replace("\\", "/")
    if key.endswith(".json"):
        key = key[:-len(".json")]
    segments = key.split("/")
    if not key or not all(SEGMENT_RE.fullmatch(s) and s != ".." for s in segments):
        raise ModelConfigError(400, "A model name may only use lowercase letters, digits, '_', '-', '.' "
                                    "and '/' for subfolders (e.g. chat/small).")
    return key


def _path(folder: str, key: str) -> str:
    return os.path.join(folder, *key.split("/")) + ".json"


def locate(key: str) -> Optional[Tuple[str, str]]:
    """``(source, path)`` of an existing config, user folder first, or None."""
    key = check_key(key)
    for source, folder in _folders():
        path = _path(folder, key)
        if os.path.isfile(path):
            return source, path
    return None


def has_default(key: str) -> bool:
    return os.path.isfile(_path(dict(_folders())["system"], check_key(key)))


def source_of(path: str) -> str:
    """"user" or "system": which folder a config file (from the model orchestrator) is in."""
    user = os.path.realpath(dict(_folders())["user"])
    return "user" if os.path.realpath(path).startswith(user + os.sep) else "system"


def read(key: str) -> dict:
    """``{key, source, has_default, content}``."""
    key = check_key(key)
    found = locate(key)
    if found is None:
        raise ModelConfigError(404, f"Model '{key}' not found.")
    source, path = found
    try:
        with open(path, encoding="utf-8") as f:
            content = json.load(f)
    except (OSError, ValueError) as e:
        raise ModelConfigError(500, f"Model '{key}' can't be read: {e}")
    return {"key": key, "source": source, "has_default": source == "user" and has_default(key),
            "content": content}


def validate(content: Any) -> List[str]:
    """
    Problems that would stop the config from loading.

    Raises:
        ModelConfigError: 400 with the list of problems.

    Returns:
        Warnings (e.g. a model type no installed engine handles).
    """
    if not isinstance(content, dict):
        raise ModelConfigError(400, ["The model config must be a JSON object."])
    errors: List[str] = []
    warnings: List[str] = []
    model_type = content.get("model_type")
    if not isinstance(model_type, str) or not model_type.strip():
        errors.append("'model_type' is required (e.g. gguf, hf, ollama, jarvis).")
    if "model_name" in content and not isinstance(content["model_name"], str):
        errors.append("'model_name' must be text.")
    if "model_properties" in content and not isinstance(content["model_properties"], dict):
        errors.append("'model_properties' must be an object.")
    else:
        properties = content.get("model_properties") or {}
        for name in ("n_ctx", "max_new_tokens", "n_gpu_layers"):
            value = properties.get(name)
            if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
                errors.append(f"'model_properties.{name}' must be a whole number.")
        for name in ("temperature", "top_p", "presence_penalty", "frequency_penalty"):
            value = properties.get(name)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
                errors.append(f"'model_properties.{name}' must be a number.")
        if model_type == "jarvis" and not properties.get("base_url"):
            warnings.append("A 'jarvis' config needs 'model_properties.base_url' (the Brain Server).")
    if errors:
        raise ModelConfigError(400, errors)
    return warnings


def _write(path: str, content: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)  # never leaves a half-written config


def save(key: str, content: Any) -> dict:
    """Saves an existing config to the user folder (a system one gets a user copy that overrides it)."""
    key = check_key(key)
    if locate(key) is None:
        raise ModelConfigError(404, f"Model '{key}' not found.")
    warnings = validate(content)
    _write(_path(dict(_folders())["user"], key), content)
    return {"key": key, "source": "user", "has_default": has_default(key), "warnings": warnings}


def create(key: str, content: Any) -> dict:
    """Creates a config in the user folder; 409 when one with that key exists in either folder."""
    key = check_key(key)
    if locate(key) is not None:
        raise ModelConfigError(409, f"Model '{key}' already exists.")
    warnings = validate(content)
    _write(_path(dict(_folders())["user"], key), content)
    return {"key": key, "source": "user", "has_default": False, "warnings": warnings}


def delete(key: str) -> dict:
    """
    Deletes the user copy of a config: ``{key, source, reverted}``, reverted when a system default
    applies again. 409 for a config only in the system folder (it would come back on the next start).
    """
    key = check_key(key)
    found = locate(key)
    if found is None:
        raise ModelConfigError(404, f"Model '{key}' not found.")
    source, path = found
    if source == "system":
        raise ModelConfigError(409, f"'{key}' is a built-in model and can't be deleted; "
                                    "save it to make your own copy.")
    os.remove(path)
    return {"key": key, "source": source, "reverted": has_default(key)}
