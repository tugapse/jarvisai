"""
Translation checks: a translated value must keep the placeholders, formatting tokens and line
structure of the source text, and be storable in a .lang file; otherwise it is rejected and the
key keeps falling back to the source language at runtime.
"""

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from ai.modules.localize.extract import field_names
from ai.services.lang_format import lang_problem
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a localized string value using a specific key.

    Args:
        key: The localization key to look up.
        **kwargs: Keyword arguments to be formatted into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.localize.translate.{key}", **kwargs)


_TOKENS_RE = re.compile(r"%\(\w+\)[sdifr]|%[sdifr]|\[/?[a-z][a-z0-9 _#-]*\]")


def avoided(translation: str, avoid: Optional[Dict[str, str]]) -> Optional[str]:
    """
    Checks if the translation contains any forbidden words or patterns specified in the 'avoid' dictionary.

    Args:
        translation: The translated string to check.
        avoid: A dictionary where keys are words/regex patterns to avoid, and values are suggested replacements.

    Returns:
        A string describing the violation if found, or None otherwise.
    """
    for word, instead in (avoid or {}).items():
        match = re.search(r"(?<![\w-])(?:" + word + r")(?!\w)", translation, re.IGNORECASE)
        if match:
            return f"uses '{match.group(0)}': write {instead} instead (language notes)"
    return None


def check_translation(key: str, source: str, translation: Any,
                      avoid: Optional[Dict[str, str]] = None) -> Optional[str]:
    """
    Validates a translated string against the source string based on structural, formatting, and content rules.

    Args:
        key: The localization key being checked.
        source: The original source string.
        translation: The proposed translated string (can be Any, will be coerced to str if not None).
        avoid: Optional dictionary specifying words/patterns to avoid in the translation.

    Returns:
        A string detailing the validation error if any, or None if the translation is valid.
    """
    if not isinstance(translation, str) or not translation.strip():
        return "missing"
    translation = translation.strip()
    problem = lang_problem(key, translation)
    if problem:
        return problem
    src_fields, tr_fields = field_names(source), field_names(translation)
    if src_fields is not None:
        tr_fields = tr_fields or []
        named = all(f and not f.isdigit() for f in src_fields + tr_fields)
        # a named field may appear twice in a language that needs it so (plural endings); `{}` and
        # `{0}` are filled by position, so their count must stay
        if (set(src_fields) != set(tr_fields)) if named else (Counter(src_fields) != Counter(tr_fields)):
            return _t("error.placeholders_differ", src_fields=src_fields, tr_fields=tr_fields)
    if Counter(_TOKENS_RE.findall(source)) != Counter(_TOKENS_RE.findall(translation)):
        return "formatting tokens differ"
    problem = avoided(translation, avoid)
    if problem:
        return problem
    if source.count("\n") != translation.count("\n"):
        return f"{source.count(chr(10)) + 1} lines became {translation.count(chr(10)) + 1}"
    return None


def collect(batch: Dict[str, str], data: Any,
            avoid: Optional[Dict[str, str]] = None) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """
    Processes a batch of source strings to determine which translations are accepted and which are rejected.

    Args:
        batch: A dictionary mapping localization keys to their source strings.
        data: The data structure containing potential translations (expected to have a 'translations' key if it's a dict).
        avoid: Optional dictionary specifying words/patterns to avoid during validation.

    Returns:
        A tuple containing:
        - accepted: A dictionary of keys mapped to their validated, stripped translations.
        - rejected: A list of dictionaries, each detailing a rejected key and the reason for rejection.
    """
    translations = data.get("translations", data) if isinstance(data, dict) else {}
    if not isinstance(translations, dict):
        translations = {}
    accepted: Dict[str, str] = {}
    rejected: List[Dict[str, str]] = []
    for key, source in batch.items():
        error = check_translation(key, source, translations.get(key), avoid)
        if error:
            rejected.append({"key": key, "reason": error})
        else:
            accepted[key] = translations[key].strip()
    return accepted, rejected