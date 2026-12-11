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
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.localize.python_literals.{key}", **kwargs)


_FIELD_RE = re.compile(r"\{[^{}]*\}")


@dataclass
class Literal:
    source: str                 # exact code segment
    template: str               # text with {placeholder} fields (braces escaped when it has any)
    exprs: List[str] = field(default_factory=list)   # placeholder expressions, in order
    specs: List[str] = field(default_factory=list)   # '!r', ':.1f', '' ... per expression
    line: int = 0
    function: str = ""          # the enclosing function or class, for context
    usage: str = ""             # the call or assignment the literal is part of, for context
    wrap: str = ""              # C-like format calls: what replaces source, around {lookup}
    markup: bool = False        # template text or text attribute: shown whenever it has words
    start: int = -1             # offset of source in the file, when the scanner knows it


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
                    raise NotText(_t("error.unreadable_expression"))
                spec = ""
                if value.conversion and value.conversion != -1:
                    spec += "!" + chr(value.conversion)
                if value.format_spec is not None:
                    if not all(isinstance(v, ast.Constant) for v in value.format_spec.values):
                        raise NotText(_t("error.nested_format_spec"))
                    spec += ":" + "".join(v.value for v in value.format_spec.values)
                out.append(("expr", expr, spec))
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _parts(node.left, code) + _parts(node.right, code)
    expr = ast.get_source_segment(code, node)
    if expr is None:
        raise NotText(_t("error.unreadable_expression"))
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
        raise NotText(_t("error.no_source"))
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
        raise NotText(_t("error.no_text"))
    return Literal(source=source, template=template, exprs=exprs, specs=specs, line=getattr(node, "lineno", 0))


def _dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _dotted(node.value) + "." + node.attr
    return ""


def index(code: str, skip_calls: Optional[List[str]] = None) -> List[Literal]:
    """
    Every string expression of the file (a '+' chain as one), docstrings left out, and the
    strings inside calls to ``skip_calls`` ('func.log' matches func.log(...) and x.func.log(...);
    'create_message' matches any *.create_message(...)).
    """
    tree = ast.parse(code)
    skip = _docstrings(tree)
    for node in ast.walk(tree):
        if skip_calls and isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name and any(name == c or name.endswith("." + c) for c in skip_calls):
                skip.update(id(child) for arg in [*node.args, *node.keywords] for child in ast.walk(arg))
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):     # its pieces are not literals of their own
            skip.update(id(child) for child in ast.walk(node) if child is not node)
        elif isinstance(node, ast.BinOp) and _is_string_expr(node):   # only the whole '+' chain
            skip.update(id(child) for child in (node.left, node.right))
    context = _context(tree)
    out: List[Literal] = []
    for node in ast.walk(tree):
        if id(node) in skip or not _is_string_expr(node):
            continue
        try:
            literal = literal_from_node(node, code)
        except NotText:
            continue
        literal.function, literal.usage = context.get(id(node), ("", ""))
        out.append(literal)
    return out


def _context(tree: ast.AST) -> Dict[int, Tuple[str, str]]:
    """node id -> (enclosing function/class name, the call or assignment target it sits in)."""
    found: Dict[int, Tuple[str, str]] = {}

    def visit(node: ast.AST, function: str, usage: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            function = node.name
        elif isinstance(node, ast.Call):
            name = _dotted(node.func) or "call"
            usage = f"{name}(...)"
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [_dotted(t) for t in targets if _dotted(t)]
            if names:
                usage = f"{names[0]} = ..."
        elif isinstance(node, ast.Return):
            usage = "return ..."
        elif isinstance(node, ast.Raise):
            usage = "raise ..."
        found[id(node)] = (function, usage)
        for child in ast.iter_child_nodes(node):
            visit(child, function, usage)

    visit(tree, "", "")
    return found


_GENERIC_NAMES = {"self", "cls", "str", "repr", "len", "int", "float", "join", "format", "get", "i", "x", "e",
                  # TypeScript/JavaScript
                  "this", "Math", "JSON", "String", "Number", "Object", "Array", "Date", "window", "document"}


def _auto_name(expr: str, taken: set) -> str:
    """
    A readable placeholder name from the expression: 'agent.name' -> 'name', 'count' -> 'count',
    "', '.join(unknown)" -> 'unknown', "refs[0] if refs else ''" -> 'refs'; else 'value1'...
    """
    expr = expr.strip()
    base = "value"
    if expr.startswith("(") and expr.endswith(")"):
        expr = expr[1:-1].strip()
    head = re.split(r"(?<!\|)\|(?!\|)", expr)[0].strip()       # TypeScript/Angular: x | pipe, count()
    head = head.replace("?.", ".").replace("!.", ".").rstrip("!")    # optional chaining, non-null
    if re.fullmatch(r"[A-Za-z_][\w.]*(\(\))?", head):
        base = head.removesuffix("()").split(".")[-1]
    else:
        try:
            tree = ast.parse(expr, mode="eval")
            calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
            names = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in calls
                     and n.id not in _GENERIC_NAMES]
            attrs = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and id(n) not in calls
                     and n.attr not in _GENERIC_NAMES]
            base = (names or attrs or ["value"])[0]
        except SyntaxError:
            pass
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
_LABEL_RE = re.compile(r"[A-ZÀ-Ý][a-zà-ÿ]{3,}[.!:]?")
_USAGE_RE = re.compile(r"%\(\w+\)[sd]|\[[^\]]*\]")
_REGEX_RE = re.compile(r"\\[sbdwSBDW]|\[\^|\(\?[:=!<P]")


_CSS_VALUE_RE = re.compile(
    r"#[0-9a-fA-F]{3,8}|(?:rgba?|hsla?|url|calc|var|(?:linear|radial|conic)-gradient|"
    r"translate(?:[XYZ]|3d)?|rotate[XYZ]?|scale(?:[XYZ]|3d)?|matrix(?:3d)?|cubic-bezier)\(.*\)", re.S)


def looks_like_text(literal: Literal) -> bool:
    """Words a person reads: a space between words, or a sentence end. Not identifiers or flags."""
    text = literal.template.replace("\0", " ").strip()
    if not _WORDS_RE.search(text) or text.startswith(("--", "http://", "https://")):
        return False
    if _REGEX_RE.search(text) or "%(prog)s" in text:
        return False       # regular expressions; argparse usage lines
    if _CSS_VALUE_RE.fullmatch(text) or "${" in text:
        return False       # colours and CSS functions; editor snippets ('pow(${1:x})')
    if _LABEL_RE.fullmatch(text):
        return True        # a one-word label, e.g. Deleted, Cancelled.
    if " " not in text and re.fullmatch(r"[\w.:/\\-]+", literal.template.replace("\0", "x")):
        return False       # identifiers, dotted keys, paths: 'cli.memory.{key}', 'a/b.py'
    # usage patterns and metavars: '%(prog)s ACTION [OPTIONS]', 'FILE' (no lowercase word left)
    words = _USAGE_RE.sub(" ", text)
    if not re.search(r"[a-zà-ÿ]{2,}", words):
        return False
    return " " in text or text[-1:] in ".!?:…"


def candidates(literals: List[Literal], skip_patterns: Optional[List[str]] = None) -> List[Literal]:
    """
    The literals worth asking about: text-like, one per source, in file order. ``skip_patterns``
    (regular expressions from the profile) leave out texts they match in full.
    """
    skips = [re.compile(p) for p in skip_patterns or []]
    seen, out = set(), []
    for lit in sorted(literals, key=lambda l: l.line):
        text = lit.template.replace("\0", "{}").strip()
        if any(p.fullmatch(text) for p in skips):
            continue
        if lit.source not in seen and (lit.markup or looks_like_text(lit)):
            seen.add(lit.source)
            out.append(lit)
    return out
