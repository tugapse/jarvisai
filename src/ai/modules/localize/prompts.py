"""The prompts of ``ai localize``, generic and filled from the project's profile.

Lookup, first match wins: ``<project>/.agents/locale/prompts/<name>.md`` (this project), the
user's ``task/localize/<name>.md`` (all projects), then the shipped one. The system prompt is
``system.md`` in the project folder, else ``system-prompt/localize.md``.
"""

import os
from typing import Dict, List

from ai.modules.localize.profile import LocaleProfile
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string using a given key from the LocaleService.

    Args:
        key: The localization key to look up.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.localize.prompts.{key}", **kwargs)


_ASSETS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "assets", "templates"))
_FALLBACK_SYSTEM = "You are a headless localization engine. Answer only in the .lang format the task shows."


def _read(path: str) -> str:
    """
    Reads the entire content of a file at the specified path.

    Args:
        path: The full path to the file.

    Returns:
        The content of the file as a string.

    Raises:
        FileNotFoundError: If the file cannot be read (though this is usually caught by the caller).
    """
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _first(paths: List[str]) -> str:
    """
    Reads content from a list of potential file paths, returning the content of the first file found.

    Args:
        paths: A list of strings, where each string is a potential file path.

    Returns:
        The content of the first existing file in the list.

    Raises:
        FileNotFoundError: If none of the provided paths point to an existing file.
    """
    for path in paths:
        if path and os.path.isfile(path):
            return _read(path)
    raise FileNotFoundError(_t("error.prompt_not_found", paths=paths[-1]))


def _user_dir() -> str:
    """
    Attempts to retrieve the user's home directory using DirectoryManager.

    Returns:
        The path to the user's directory, or an empty string if retrieval fails.
    """
    try:
        from ai.services.directory_manager import DirectoryManager
        return DirectoryManager().get_user_directory()
    except Exception:
        return ""


def _system_dir() -> str:
    """
    Attempts to retrieve the system directory using DirectoryManager.

    Returns:
        The path to the system directory, or an empty string if retrieval fails.
    """
    try:
        from ai.services.directory_manager import DirectoryManager
        return DirectoryManager().get_system_dir()
    except Exception:
        return ""


def task_template(profile: LocaleProfile, name: str) -> str:
    """
    Determines the appropriate template content for a specific localization task.

    It searches in the project state, the user's task directory, and finally a hardcoded assets directory.

    Args:
        profile: The LocaleProfile containing project configuration.
        name: The name of the task template to look up.

    Returns:
        The content of the found template file as a string.

    Raises:
        FileNotFoundError: If no template file can be found in any location.
    """
    user = _user_dir()
    return _first([
        profile.state_path("prompts", f"{name}.md"),
        os.path.join(user, "task", "localize", f"{name}.md") if user else "",
        os.path.join(_ASSETS, "user", "task", "localize", f"{name}.md"),
    ])


def system_prompt(profile: LocaleProfile) -> str:
    """
    Determines the system prompt content for the localization process.

    It searches in the project state, the system directory, and finally a hardcoded assets directory.

    Args:
        profile: The LocaleProfile containing project configuration.

    Returns:
        The content of the system prompt as a string, or a predefined fallback message if not found.
    """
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
    """
    Generates a dictionary of variables to be injected into the prompt template.

    These variables include language codes, extraction rules, key style, and glossary information.

    Args:
        profile: The LocaleProfile containing project configuration.
        target_lang: The target language code (defaults to empty string).

    Returns:
        A dictionary mapping variable names to their string values.
    """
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
    """
    Replaces placeholders in a template string with corresponding values from a dictionary.

    Placeholders are expected to be in the format {{VARIABLE_NAME}}.

    Args:
        template: The string containing placeholders.
        values: A dictionary of variable names and their replacement values.

    Returns:
        The fully rendered string.
    """
    for name, value in values.items():
        template = template.replace("{{" + name + "}}", value)
    return template


def task(profile: LocaleProfile, name: str, target_lang: str = "") -> str:
    """
    Generates the final, rendered task prompt for localization.

    This function fetches the template, gathers all necessary variables, and renders the final prompt.

    Args:
        profile: The LocaleProfile containing project configuration.
        name: The name of the task template to use.
        target_lang: The target language code for context-specific variables.

    Returns:
        The complete, rendered prompt string.
    """
    return render(task_template(profile, name), variables(profile, target_lang))