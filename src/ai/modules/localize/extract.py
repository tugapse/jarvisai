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
    """
    Retrieves a localized string from the LocaleService using the provided key.

    Args:
        key: The localization key to look up.
        **kwargs: Optional arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"modules.localize.extract.{key}", **kwargs)


_WORDS_RE = re.compile(r"[^\W\d_]{2,}", re.UNICODE)


@dataclass
class Item:
    """
    Represents a localized string extracted from source code.

    Attributes:
        key: The localization key.
        text: The catalog value: what the user reads, without edge whitespace.
        source: The literal (or expression) exactly as written in the code.
        placeholders: A dictionary mapping placeholder names to their original expressions.
        lead: Whitespace or line breaks before the text, kept in the code.
        trail: Whitespace or line breaks after the text.
        wrap: C-like format calls: what replaces source, around {lookup}.
        also: A list of other texts, word for word the same.
    """
    key: str
    text: str                 # the catalog value: what the user reads, without edge whitespace
    source: str               # the literal (or expression) exactly as written in the code
    placeholders: Dict[str, str] = field(default_factory=dict)   # name -> original expression
    lead: str = ""            # whitespace / line breaks before the text, kept in the code
    trail: str = ""           # ... and after it
    wrap: str = ""            # C-like format calls: what replaces source, around {lookup}
    also: List[str] = field(default_factory=list)   # templates: other texts, word for word the same

    def to_dict(self) -> Dict[str, Any]:
        """
        Converts the Item instance to a dictionary, excluding fields that are empty
        unless they are 'key', 'text', or 'source'.

        Returns:
            Dict[str, Any]: A dictionary representation of the Item.
        """
        data = asdict(self)
        return {k: v for k, v in data.items() if v or k in ("key", "text", "source")}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Item":
        """
        Creates an Item instance from a dictionary.

        Args:
            data: The dictionary containing item data.

        Returns:
            Item: The constructed Item object.
        """
        return cls(key=data["key"], text=data["text"], source=data["source"],
                   placeholders=dict(data.get("placeholders") or {}),
                   lead=data.get("lead", ""), trail=data.get("trail", ""), wrap=data.get("wrap", ""),
                   also=list(data.get("also") or []))


# --------------------------------------------------------------------------- candidates

def index_literals(profile, code: str, ext: str) -> Optional[List[pl.Literal]]:
    """
    Indexes string literals found in the provided code based on the file extension.

    For Python, it uses the syntax tree. For C-like, HTML, or JS-like languages,
    it uses specialized scanners.

    Args:
        profile: A profile object containing configuration details (e.g., skip calls).
        code: The source code string to scan.
        ext: The file extension of the code.

    Returns:
        Optional[List[pl.Literal]]: A list of found literal objects, or None if the
        language is not supported for literal indexing.
    """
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
    """
    Scans code (specifically TS/JS) to find the start and end offsets of Angular inline templates
    defined using ``template: `...` ``.

    It excludes templates containing interpolation syntax like `${}` or escaped backticks.

    Args:
        code: The source code string.

    Returns:
        List[Tuple[int, int]]: A list of tuples, where each tuple is (start_offset, end_offset)
                               for a template body.
    """
    from ai.modules.localize import clike_literals as cl
    spans = []
    for m in _INLINE_TEMPLATE_RE.finditer(code):
        end = cl._quoted_end(code, m.end() - 1, "`")
        body = code[m.end():end - 1]
        if end <= len(code) and code[end - 1:end] == "`" and "${" not in body and "\\`" not in body:
            spans.append((m.end(), end - 1))
    return spans


def _docstring_nodes(tree: ast.AST) -> set:
    """
    Identifies the unique IDs of string constants that appear as docstrings in the AST.

    Args:
        tree: The parsed AST of the code.

    Returns:
        set: A set of unique IDs corresponding to docstring string constants.
    """
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _looks_like_text(value: str) -> bool:
    """
    Determines if a string value appears to be user-readable text.

    It checks if the string contains at least one word (based on _WORDS_RE) and
    if it contains spaces or ends with common punctuation marks.

    Args:
        value: The string to check.

    Returns:
        bool: True if the string looks like readable text, False otherwise.
    """
    text = value.strip()
    if not _WORDS_RE.search(text):
        return False
    return " " in text or text[-1:] in ".!?:..."


def has_candidates(code: str, ext: str = "py") -> bool:
    """
    Checks if the provided code file contains any potential string literals that
    are worth sending to the model for localization.

    For Python, it specifically checks for non-docstring string constants that
    look like user-readable text. For other languages, it defaults to True.

    Args:
        code: The source code string.
        ext: The file extension of the code. Defaults to "py".

    Returns:
        bool: True if candidates are likely present, False otherwise.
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
    """
    Parses a format string to extract the names of its replacement fields.

    Args:
        text: The format string (e.g., "Hello, {name}").

    Returns:
        Optional[List[str]]: A list of field names found, or None if parsing fails.
    """
    try:
        return [name for _, name, _, _ in string.Formatter().parse(text) if name is not None]
    except ValueError:
        return None


def check_item(raw: Any, code: str, literals: Optional[List[pl.Literal]] = None,
               candidates: Optional[List[pl.Literal]] = None) -> Tuple[Optional[Item], Optional[str]]:
    """
    Processes a raw item (from model output) to convert it into a structured Item object,
    or returns an error reason if it cannot be validated.

    The text and placeholders are derived from the code; the model provides the key and may rename placeholders.

    Args:
        raw: The raw item data, which can be a dictionary or a candidate ID.
        code: The source code string.
        literals: Pre-indexed list of string literals (if applicable).
        candidates: Pre-indexed list of literal candidates (if applicable).

    Returns:
        Tuple[Optional[Item], Optional[str]]: A tuple containing the validated Item,
        or an error message string.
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
    """
    Splits a string into three parts: leading whitespace/newlines, the core text, and trailing whitespace/newlines.

    Args:
        text: The input string.

    Returns:
        Tuple[str, str, str]: (lead, core, trail).
    """
    core = text.strip()
    return text[: len(text) - len(text.lstrip())], core, text[len(text.rstrip()):]


def _render_literal(key: str, literal: pl.Literal, rename: Dict[str, str]) -> Tuple[Optional[Item], Optional[str]]:
    """
    Renders a literal object into an Item, applying placeholder renames and checking for language-specific problems.

    Args:
        key: The localization key.
        literal: The pl.Literal object found in the code.
        rename: A dictionary of placeholder name renames provided by the model.

    Returns:
        Tuple[Optional[Item], Optional[str]]: The resulting Item, or an error message.
    """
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
    """
    Handles languages without a syntax tree by searching for the exact text quoted in the source code.

    Args:
        key: The localization key.
        text: The text to search for.
        code: The full source code string.

    Returns:
        Tuple[Optional[Item], Optional[str]]: The Item if found, or an error message.
    """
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
    Parses raw entries received from the model's localization answer.

    It distinguishes between candidate IDs (starting with a digit) and direct text entries.
    For candidate IDs, it extracts placeholder renames if present below the ID line.

    Args:
        entries: A dictionary where keys are localization keys and values are multi-line strings from the model.

    Returns:
        List[Dict[str, Any]]: A list of dictionaries, each representing a parsed item (either a candidate or text entry).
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
    """
    Checks if the text from a raw item already exists in the catalog provided by the existing localization data.

    Args:
        raw: The raw item data (dictionary or other type).
        existing: A dictionary mapping keys to already localized texts.

    Returns:
        bool: True if the text is already present in the existing catalog.
    """
    text = raw.get("text") if isinstance(raw, dict) else None
    return isinstance(text, str) and text.strip() in {v.strip() for v in existing.values()}


def collect(raw_items: Iterable[Any], code: str, existing: Dict[str, str],
            accepted: Optional[Dict[str, Item]] = None,
            literals: Optional[List[pl.Literal]] = None,
            candidates: Optional[List[pl.Literal]] = None,
            rename_taken: bool = True) -> Tuple[Dict[str, Item], List[Dict[str, str]]]:
    """
    Processes a batch of raw items against the source code and the existing localization catalog.

    It handles:
    1. Skipping already processed literals.
    2. Skipping literals that are already present in the existing catalog.
    3. Detecting key conflicts: if a key is held by another text (in catalog or current batch),
       it may be rejected or given a numeric suffix based on `rename_taken`.

    Args:
        raw_items: An iterable of raw items from the model.
        code: The source code string.
        existing: The current localization catalog (key -> text).
        accepted: An optional dictionary to accumulate accepted items (extended in place).
        literals: Pre-indexed list of string literals.
        candidates: Pre-indexed list of literal candidates.
        rename_taken: If True, keys that conflict with existing/accepted items are suffixed (e.g., key_2).

    Returns:
        Tuple[Dict[str, Item], List[Dict[str, str]]]: A tuple containing the dictionary of newly accepted items,
        and a list of rejected items with their reasons.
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
    Adds 'also' entries to existing Item objects if a literal candidate matches the text
    of an already accepted item, provided the candidate is not already taken or complex.

    This helps capture related phrases (like titles and aria-labels) under the same key.

    Args:
        accepted: The dictionary of already accepted Item objects.
        candidates: The list of all available literal candidates.

    Returns:
        int: The total number of new 'also' entries added.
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