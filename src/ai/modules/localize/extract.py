"""
Extraction checks: which files are worth a model call, and which extracted strings can be trusted.

The model returns, per string, its key, the text the user reads, and ``source``: the literal
exactly as written in the code. ``source`` must be found in the file, so a paraphrased or
invented string is rejected instead of ending up in the catalog.
"""

import ast
import re
import string
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ai.modules.localize import python_literals as pl
from ai.services.lang_format import KEY_RE, lang_problem
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.localize.extract.{key}", **kwargs)


_WORDS_RE = re.compile(r"[^\W\d_]{2,}", re.UNICODE)


@dataclass
class Item:
    key: str
    text: str                 # the catalog value: what the user reads, without edge whitespace
    source: str               # the literal (or expression) exactly as written in the code
    placeholders: Dict[str, str] = field(default_factory=dict)   # name -> original expression
    lead: str = ""            # whitespace / line breaks before the text, kept in the code
    trail: str = ""           # ... and after it
    wrap: str = ""            # C-like format calls: what replaces source, around {lookup}
    also: List[str] = field(default_factory=list)   # templates: other texts, word for word the same

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        return {k: v for k, v in data.items() if v or k in ("key", "text", "source")}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Item":
        return cls(key=data["key"], text=data["text"], source=data["source"],
                   placeholders=dict(data.get("placeholders") or {}),
                   lead=data.get("lead", ""), trail=data.get("trail", ""), wrap=data.get("wrap", ""),
                   also=list(data.get("also") or []))


# --------------------------------------------------------------------------- candidates

def index_literals(profile, code: str, ext: str) -> Optional[List[pl.Literal]]:
    """The file's string literals (Python: syntax tree; C-like: scanner), or None when the
    language isn't supported here (the model then copies the texts)."""
    skip = list(profile.skip_calls) + profile.accessor_calls()
    if ext == "py":
        return pl.index(code, skip)
    from ai.modules.localize import clike_literals as cl
    from ai.modules.localize import html_literals as hl
    if ext in hl.HTML:
        return hl.index(code, skip, profile.template_attributes or None)
    if ext in cl.CLIKE:
        calls = [cl.FormatCall(names=list(c.get("names") or []), arg=int(c.get("arg", 0)),
                               wrap=str(c.get("wrap") or cl.FormatCall.wrap), style=str(c.get("style") or "rust"))
                 for c in profile.format_calls]
        literals = cl.index(code, ext, skip, calls)
        spans = inline_templates(code) if profile.template_ext and ext in cl.JS_LIKE else []
        if not spans:
            return literals
        # Angular inline templates (template: `...`): their texts come from the template scanner
        inside = [lit for lit in literals if any(a - 1 <= lit.start < b + 1 for a, b in spans)]
        literals = [lit for lit in literals if lit not in inside]
        for a, b in spans:
            for lit in hl.index(code[a:b], skip, profile.template_attributes or None):
                lit.start += a
                lit.line += code.count("\n", 0, a)
                literals.append(lit)
        return sorted(literals, key=lambda lit: lit.start)
    return None


_INLINE_TEMPLATE_RE = re.compile(r"\btemplate\s*:\s*`")


def inline_templates(code: str) -> List[Tuple[int, int]]:
    """TS/JS: the bodies (start, end offsets) of Angular inline templates, ``template: `...` ``.
    One with ``${}`` in it is code that builds the template, not a template: left out."""
    from ai.modules.localize import clike_literals as cl
    spans = []
    for m in _INLINE_TEMPLATE_RE.finditer(code):
        end = cl._quoted_end(code, m.end() - 1, "`")
        body = code[m.end():end - 1]
        if end <= len(code) and code[end - 1:end] == "`" and "${" not in body and "\\`" not in body:
            spans.append((m.end(), end - 1))
    return spans


def _docstring_nodes(tree: ast.AST) -> set:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _looks_like_text(value: str) -> bool:
    text = value.strip()
    if not _WORDS_RE.search(text):
        return False
    return " " in text or text[-1:] in ".!?:…"


def has_candidates(code: str, ext: str = "py") -> bool:
    """
    False only when the file surely has nothing for the user to read (Python: no string literal
    with words outside docstrings), so no model call is spent on it. Other languages: True.
    """
    if ext != "py":
        return True
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True
    docstrings = _docstring_nodes(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            if _looks_like_text(node.value):
                return True
    return False


# --------------------------------------------------------------------------- items

def field_names(text: str) -> Optional[List[str]]:
    """The replacement fields of a format string ('{agent}', '{0}', '{}'), None when it doesn't parse."""
    try:
        return [name for _, name, _, _ in string.Formatter().parse(text) if name is not None]
    except ValueError:
        return None


def check_item(raw: Any, code: str, literals: Optional[List[pl.Literal]] = None,
               candidates: Optional[List[pl.Literal]] = None) -> Tuple[Optional[Item], Optional[str]]:
    """
    A picked string as an Item, or the reason it is rejected.

    - ``{"key", "id", "rename"}`` (Python, CANDIDATES given): the literal is candidate ``id``.
    - ``{"key", "text"}``: the literal whose text matches (Python: from the syntax tree; other
      languages: the text found quoted in the file).
    The text and placeholders always come from the code; the model gives the key and may rename
    placeholders.
    """
    if not isinstance(raw, dict):
        return None, _t("error.not_an_entry")
    key = raw.get("key")
    if not isinstance(key, str) or not KEY_RE.match(key) or "." not in key:
        return None, f"invalid key {key!r} (use group.name)"
    rename = raw.get("rename") or {}
    if raw.get("id") is not None:
        if candidates is None:
            return None, _t("error.candidate_numbers_only_with_candidates")
        try:
            index = int(raw["id"]) - 1
            if index < 0:
                raise IndexError
            literal = candidates[index]
        except (ValueError, TypeError, IndexError):
            return None, f"unknown candidate number {raw.get('id')!r}"
        return _render_literal(key, literal, rename)
    text = raw.get("text")
    if not isinstance(text, str) or not text.strip():
        return None, "empty text"
    if literals is not None:
        literal = pl.locate(literals, text, raw.get("source") or "")
        if literal is None:
            return None, NO_LITERAL
        return _render_literal(key, literal, rename)
    return _quoted(key, text, code)


def _split_edges(text: str) -> Tuple[str, str, str]:
    core = text.strip()
    return text[: len(text) - len(text.lstrip())], core, text[len(text.rstrip()):]


def _render_literal(key: str, literal: pl.Literal, rename: Dict[str, str]) -> Tuple[Optional[Item], Optional[str]]:
    _, auto = pl.render(literal, {})
    names = {expr.strip(): rename.get(name, name) for name, expr in auto.items()}
    rendered, found = pl.render(literal, names)
    lead, core, trail = _split_edges(rendered)
    core = "\n".join(line.rstrip() for line in core.split("\n"))   # spaces before a line break don't show
    problem = lang_problem(key, core)
    if problem:
        return None, problem
    return Item(key=key, text=core, source=literal.source, placeholders=found, lead=lead, trail=trail,
                wrap=getattr(literal, "wrap", "")), None


def _quoted(key: str, text: str, code: str) -> Tuple[Optional[Item], Optional[str]]:
    """Languages without a syntax tree here: the text must appear quoted, as is, in the file."""
    if any(field_names(text) or []):
        return None, "placeholders are only supported for Python sources"
    for quote in ('"', "'", "`"):
        source = quote + text + quote
        if source in code:
            lead, core, trail = _split_edges(text)
            problem = lang_problem(key, core)
            if problem:
                return None, problem
            return Item(key=key, text=core, source=source, lead=lead, trail=trail), None
    return None, "text not found quoted in the file: copy it exactly"


def parse_answer(entries: Dict[str, str]) -> List[Dict[str, Any]]:
    """
    Raw items from the model's .lang answer: a value that starts with a number is a candidate
    (with optional 'old = new' placeholder renames below it), anything else is the text.
    """
    items = []
    for key, value in entries.items():
        lines = value.split("\n")
        first = lines[0].strip().lstrip("#")
        if first.isdigit():
            rename = {}
            for line in lines[1:]:
                old, sep, new = line.partition("=")
                if sep and old.strip().isidentifier() and new.strip().isidentifier():
                    rename[old.strip()] = new.strip()
            items.append({"key": key, "id": int(first), "rename": rename})
        else:
            items.append({"key": key, "text": value})
    return items


NO_LITERAL = "no string literal in the file has this text: copy the text exactly, as the user reads it"


def _already_localized(raw: Any, existing: Dict[str, str]) -> bool:
    """A text the catalog already holds and the file no longer has as a literal: injected before."""
    text = raw.get("text") if isinstance(raw, dict) else None
    return isinstance(text, str) and text.strip() in {v.strip() for v in existing.values()}


def collect(raw_items: Iterable[Any], code: str, existing: Dict[str, str],
            accepted: Optional[Dict[str, Item]] = None,
            literals: Optional[List[pl.Literal]] = None,
            candidates: Optional[List[pl.Literal]] = None,
            rename_taken: bool = True) -> Tuple[Dict[str, Item], List[Dict[str, str]]]:
    """
    Checks raw items against the file and the catalog the file already has. One key per literal:
    a literal already taken (e.g. sent again in a retry) is skipped. A key another text holds
    gets a numeric suffix with ``rename_taken``, else it is rejected so the model names it again.
    Returns (accepted items by key, rejected [{key, reason}]); ``accepted`` is extended in place.
    """
    accepted = {} if accepted is None else accepted
    rejected: List[Dict[str, str]] = []
    for raw in raw_items:
        item, error = check_item(raw, code, literals, candidates)
        key = raw.get("key") if isinstance(raw, dict) else None
        if error is None and any(i.source == item.source for i in accepted.values()):
            continue
        if error == NO_LITERAL and _already_localized(raw, existing):
            continue
        if error is None and not rename_taken:
            holder = existing.get(item.key) if item.key in existing else \
                (accepted[item.key].text if item.key in accepted else None)
            if holder is not None and holder != item.text:
                error = (_t("error.key_taken_by_another", holder=holder[:60], item=item.text[:60]))
        if error is None:
            # a key taken by another text (in the catalog, or earlier in this answer) gets a suffix
            base, n = item.key, 2
            while (item.key in existing and existing[item.key] != item.text) or \
                    (item.key in accepted and accepted[item.key].text != item.text):
                item.key = f"{base}_{n}"
                n += 1
        if error:
            rejected.append({"key": str(key), "reason": error,
                             "source": str(raw.get("source", ""))[:120] if isinstance(raw, dict) else ""})
            continue
        accepted.setdefault(item.key, item)
    return accepted, rejected


def add_repeats(accepted: Dict[str, Item], candidates: Optional[List[pl.Literal]]) -> int:
    """
    Templates: a text or text attribute the model left out that reads exactly like one it picked
    (a ``title`` and an ``aria-label`` with the same words) gets the same key, as an ``also``
    source. Returns how many were added.
    """
    taken = {i.source for i in accepted.values()} | {s for i in accepted.values() for s in i.also}
    by_text = {i.text: i for i in accepted.values() if not i.placeholders and not i.lead and not i.trail}
    added = 0
    for literal in candidates or []:
        if not literal.markup or literal.exprs or literal.source in taken:
            continue
        item = by_text.get(literal.template.strip())
        if item is not None:
            item.also.append(literal.source)
            taken.add(literal.source)
            added += 1
    return added
