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
    return LocaleService.get_instance().get(f"modules.localize.translate.{key}", **kwargs)


_TOKENS_RE = re.compile(r"%\(\w+\)[sdifr]|%[sdifr]|\[/?[a-z][a-z0-9 _#-]*\]")


def avoided(translation: str, avoid: Optional[Dict[str, str]]) -> Optional[str]:
    """The first word of ``avoid`` (profile: word or regex -> what to write instead) found in the
    translation, as a reason for the model, or None."""
    for word, instead in (avoid or {}).items():
        match = re.search(r"(?<![\w-])(?:" + word + r")(?!\w)", translation, re.IGNORECASE)
        if match:
            return f"uses '{match.group(0)}': write {instead} instead (language notes)"
    return None


def check_translation(key: str, source: str, translation: Any,
                      avoid: Optional[Dict[str, str]] = None) -> Optional[str]:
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
    """Valid translations of a batch (full key -> text) and the rejected ones."""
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
