"""
The prompts of ``ai localize``, generic and filled from the project's profile.

Lookup, first match wins: ``<project>/.agents/locale/prompts/<name>.md`` (this project), the
user's ``task/localize/<name>.md`` (all projects), then the shipped one. The system prompt is
``system.md`` in the project folder, else ``system-prompt/localize.md``.
"""

import os
from typing import Dict, List

from ai.modules.localize.profile import LocaleProfile
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.localize.prompts.{key}", **kwargs)


_ASSETS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "assets", "templates"))
_FALLBACK_SYSTEM = "You are a headless localization engine. Answer only in the .lang format the task shows."


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _first(paths: List[str]) -> str:
    for path in paths:
        if path and os.path.isfile(path):
            return _read(path)
    raise FileNotFoundError(_t("error.prompt_not_found", paths=paths[-1]))


def _user_dir() -> str:
    try:
        from ai.services.directory_manager import DirectoryManager
        return DirectoryManager().get_user_directory()
    except Exception:
        return ""


def _system_dir() -> str:
    try:
        from ai.services.directory_manager import DirectoryManager
        return DirectoryManager().get_system_dir()
    except Exception:
        return ""


def task_template(profile: LocaleProfile, name: str) -> str:
    user = _user_dir()
    return _first([
        profile.state_path("prompts", f"{name}.md"),
        os.path.join(user, "task", "localize", f"{name}.md") if user else "",
        os.path.join(_ASSETS, "user", "task", "localize", f"{name}.md"),
    ])


def system_prompt(profile: LocaleProfile) -> str:
    system = _system_dir()
    try:
        return _first([
            profile.state_path("prompts", "system.md"),
            os.path.join(system, "system-prompt", "localize.md") if system else "",
            os.path.join(_ASSETS, "system", "system-prompt", "localize.md"),
        ])
    except FileNotFoundError:
        return _FALLBACK_SYSTEM


def variables(profile: LocaleProfile, target_lang: str = "") -> Dict[str, str]:
    rules = "\n".join(f"- {rule}" for rule in profile.extract_rules)
    return {
        "SOURCE_LANG": profile.source_lang,
        "TARGET_LANG": target_lang,
        "EXTRACT_RULES": rules,
        "KEY_STYLE": profile.key_style,
        "ACCESSOR": profile.accessor_description(),
        "GLOSSARY": ", ".join(profile.glossary) or "(none)",
        "LANGUAGE_NOTES": profile.language_notes.get(target_lang, ""),
        "AVOID": "\n".join(f"- never '{word.replace('|', "' or '")}': write {instead}" for word, instead in
                           profile.avoid.get(target_lang, {}).items()
                           if word.replace("|", "").replace(" ", "").isalpha()) or "(none)",
    }


def render(template: str, values: Dict[str, str]) -> str:
    for name, value in values.items():
        template = template.replace("{{" + name + "}}", value)
    return template


def task(profile: LocaleProfile, name: str, target_lang: str = "") -> str:
    return render(task_template(profile, name), variables(profile, target_lang))

