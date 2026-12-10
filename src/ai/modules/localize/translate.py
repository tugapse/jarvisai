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


def check_translation(key: str, source: str, translation: Any) -> Optional[str]:
    if not isinstance(translation, str) or not translation.strip():
        return "missing"
    translation = translation.strip()
    problem = lang_problem(key, translation)
    if problem:
        return problem
    src_fields, tr_fields = field_names(source), field_names(translation)
    if src_fields is not None and Counter(src_fields) != Counter(tr_fields or []):
        return _t("error.placeholders_differ", src_fields=sorted(set(src_fields)), tr_fields=sorted(set(tr_fields or [])))
    if Counter(_TOKENS_RE.findall(source)) != Counter(_TOKENS_RE.findall(translation)):
        return _t("error.formatting_tokens_differ")
    if source.count("\n") != translation.count("\n"):
        return _t("error.line_count_mismatch", source=source.count(chr(10)) + 1, translation=translation.count(chr(10)) + 1)
    return None


def collect(batch: Dict[str, str], data: Any) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """Valid translations of a batch (full key -> text) and the rejected ones."""
    translations = data.get("translations", data) if isinstance(data, dict) else {}
    if not isinstance(translations, dict):
        translations = {}
    accepted: Dict[str, str] = {}
    rejected: List[Dict[str, str]] = []
    for key, source in batch.items():
        error = check_translation(key, source, translations.get(key))
        if error:
            rejected.append({"key": key, "reason": error})
        else:
            accepted[key] = translations[key].strip()
    return accepted, rejected
