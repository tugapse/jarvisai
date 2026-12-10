"""
Python string literals, read from the file's syntax tree.

For Python sources the model only points at a string (its text, or a snippet around it) and
names it; the literal itself, its exact text and its placeholders come from the code:

    f"Agent {agent.name} undefined."  ->  text 'Agent {name} undefined.', placeholders {'name': 'agent.name'}
    "Not found: " + ", ".join(x)      ->  text 'Not found: {value1}', placeholders {'value1': '", ".join(x)'}

so a paraphrase, an invented string or a whole statement given as ``source`` can't reach the
catalog or the code.
"""

import ast
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

_FIELD_RE = re.compile(r"\{[^{}]*\}")


@dataclass
class Literal:
    source: str                 # exact code segment
    template: str               # text with {placeholder} fields (braces escaped when it has any)
    exprs: List[str] = field(default_factory=list)   # placeholder expressions, in order
    specs: List[str] = field(default_factory=list)   # '!r', ':.1f', '' ... per expression
    line: int = 0


class NotText(Exception):
    pass


def _docstrings(tree: ast.AST) -> set:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _escape(text: str) -> str:
    return text.replace("{", "{{").replace("}", "}}")


def _parts(node: ast.AST, code: str) -> List[Tuple[str, str, str]]:
    """('text', value, '') and ('expr', source, spec) parts of a string expression."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [("text", node.value, "")]
    if isinstance(node, ast.JoinedStr):
        out = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                out.append(("text", value.value, ""))
            elif isinstance(value, ast.FormattedValue):
                expr = ast.get_source_segment(code, value.value)
                if expr is None:
                    raise NotText("unreadable expression")
                spec = ""
                if value.conversion and value.conversion != -1:
                    spec += "!" + chr(value.conversion)
                if value.format_spec is not None:
                    if not all(isinstance(v, ast.Constant) for v in value.format_spec.values):
                        raise NotText("nested format spec")
                    spec += ":" + "".join(v.value for v in value.format_spec.values)
                out.append(("expr", expr, spec))
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _parts(node.left, code) + _parts(node.right, code)
    expr = ast.get_source_segment(code, node)
    if expr is None:
        raise NotText("unreadable expression")
    return [("expr", expr, "")]


def _is_string_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_string_expr(node.left) or _is_string_expr(node.right)
    return False


def literal_from_node(node: ast.AST, code: str) -> Literal:
    source = ast.get_source_segment(code, node)
    if source is None:
        raise NotText("no source")
    parts = _parts(node, code)
    has_exprs = any(kind == "expr" for kind, _, _ in parts)
    template, exprs, specs = "", [], []
    for kind, value, spec in parts:
        if kind == "text":
            template += _escape(value) if has_exprs else value
        else:
            template += "\0"            # filled with names later
            exprs.append(value)
            specs.append(spec)
    if not any(kind == "text" and value.strip() for kind, value, _ in parts):
        raise NotText("no text")
    return Literal(source=source, template=template, exprs=exprs, specs=specs, line=getattr(node, "lineno", 0))


def index(code: str) -> List[Literal]:
    """Every string expression of the file (a '+' chain as one), docstrings left out."""
    tree = ast.parse(code)
    skip = _docstrings(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):     # its pieces are not literals of their own
            skip.update(id(child) for child in ast.walk(node) if child is not node)
        elif isinstance(node, ast.BinOp) and _is_string_expr(node):   # only the whole '+' chain
            skip.update(id(child) for child in (node.left, node.right))
    out: List[Literal] = []
    for node in ast.walk(tree):
        if id(node) in skip or not _is_string_expr(node):
            continue
        try:
            out.append(literal_from_node(node, code))
        except NotText:
            continue
    return out


def _auto_name(expr: str, taken: set) -> str:
    """'agent.name' -> 'name', 'count' -> 'count', anything else -> 'value1', 'value2'..."""
    expr = expr.strip()
    base = expr.split(".")[-1] if re.fullmatch(r"[A-Za-z_][\w.]*", expr) else "value"
    if base != "value" and base not in taken:
        return base
    n = 1
    while f"{base}{n}" in taken:
        n += 1
    return f"{base}{n}"


def render(literal: Literal, names_by_expr: Dict[str, str]) -> Tuple[str, Dict[str, str]]:
    """The catalog text and placeholders of a literal, using the model's names where they fit."""
    placeholders: Dict[str, str] = {}
    by_expr: Dict[str, str] = {}
    text = literal.template
    for expr, spec in zip(literal.exprs, literal.specs):
        key = expr.strip()
        if key not in by_expr:
            wanted = names_by_expr.get(key)
            name = wanted if wanted and wanted.isidentifier() and wanted not in placeholders \
                else _auto_name(key, set(placeholders))
            by_expr[key] = name
            placeholders[name] = expr
        text = text.replace("\0", "{" + by_expr[key] + spec + "}", 1)
    return text, placeholders


def _normalize(text: str, template: bool = False) -> str:
    """Text compared with fields as '{}' and whitespace collapsed; a template's escaped braces undone."""
    if template and "\0" in text:
        text = text.replace("{{", "{").replace("}}", "}").replace("\0", "{}")
    return " ".join(_FIELD_RE.sub("{}", text).split())


def locate(literals: List[Literal], text: str, source: str) -> Optional[Literal]:
    """
    The literal the model meant: its source exactly, else the only literal (inside its source
    snippet, else anywhere in the file) whose text matches the model's text.
    """
    for lit in literals:
        if lit.source == source.strip():
            return lit
    wanted = _normalize(text)
    matching = [lit for lit in literals if _normalize(lit.template, True) == wanted]
    inside = [lit for lit in matching if lit.source in source]
    for group in (inside, matching):
        distinct = {lit.source for lit in group}
        if len(distinct) == 1:
            return group[0]
    return None


_WORDS_RE = re.compile(r"[^\W\d_]{2,}", re.UNICODE)
_USAGE_RE = re.compile(r"%\(\w+\)[sd]|\[[^\]]*\]")


def looks_like_text(literal: Literal) -> bool:
    """Words a person reads: a space between words, or a sentence end. Not identifiers or flags."""
    text = literal.template.replace("\0", " ").strip()
    if not _WORDS_RE.search(text) or text.startswith(("--", "http://", "https://")):
        return False
    # usage patterns and metavars: '%(prog)s ACTION [OPTIONS]', 'FILE' (no lowercase word left)
    words = _USAGE_RE.sub(" ", text)
    if not re.search(r"[a-zà-ÿ]{2,}", words):
        return False
    return " " in text or text[-1:] in ".!?:…"


def candidates(literals: List[Literal]) -> List[Literal]:
    """The literals worth asking about: text-like, one per source, in file order."""
    seen, out = set(), []
    for lit in sorted(literals, key=lambda l: l.line):
        if lit.source not in seen and looks_like_text(lit):
            seen.add(lit.source)
            out.append(lit)
    return out
