"""Puts catalog lookups in the code.

1. Deterministic pass: every extracted ``source`` found exactly once in the file is replaced by
   its lookup (``_t("key", name=expr)``), with the edge whitespace the catalog can't hold kept
   in the code: ``print("\\nDone.")`` -> ``print("\\n" + _t("status.done"))``.
2. What is left (a literal found several times, or no longer found) goes to the model, which
   returns edits {old, new}; each ``old`` must occur exactly once.
3. The helper and its import come from the profile, never from the model. The result must
   compile and use only keys of the catalog, else the file is left untouched.
"""

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Retrieves a localized string from the service using the provided key and optional keyword arguments."""
    return LocaleService.get_instance().get(f"modules.localize.inject.{key}", **kwargs)


import ast
import json
import os
import re
from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from ai.modules.localize.extract import Item
from ai.modules.localize.profile import LocaleProfile
from ai.modules.localize.clike_literals import JS_LIKE


@dataclass
class InjectResult:
    """Holds the result of the injection process."""
    code: str
    applied: List[str] = field(default_factory=list)
    leftovers: List[Item] = field(default_factory=list)


def lookup_expression(profile: LocaleProfile, item: Item) -> str:
    """
    The code that replaces ``item.source``: the accessor, with the kept edge whitespace joined
    around it (``accessor.edges``, default Python's ``("\\n" + expr)``), inside the format call's
    ``wrap`` when the literal was a format string (``"{}", expr``).
    """
    expr = profile.accessor(item.key, item.placeholders)
    if item.wrap and ("{lead}" in item.wrap or "{trail}" in item.wrap):
        # the format call's own format string keeps the edges: "{lead}{}{trail}", expr
        return (item.wrap.replace("{lead}", json.dumps(item.lead)[1:-1])
                .replace("{trail}", json.dumps(item.trail)[1:-1]).replace("{lookup}", expr))
    if item.lead or item.trail:
        if profile.accessor_edges:
            expr = (profile.accessor_edges.replace("{lead}", json.dumps(item.lead)[1:-1])
                    .replace("{trail}", json.dumps(item.trail)[1:-1]).replace("{lookup}", expr))
        else:
            def quoted(text: str) -> str:
                """Quotes text appropriately for embedding in Python string concatenation."""
                if item.source[:1] == "'":          # JS/TS in a template attribute: keep single quotes
                    return "'" + json.dumps(text)[1:-1].replace('\\"', '"').replace("'", "\\'") + "'"
                return json.dumps(text)
            parts = ([quoted(item.lead)] if item.lead else []) + [expr] + \
                    ([quoted(item.trail)] if item.trail else [])
            expr = "(" + " + ".join(parts) + ")"
    if item.wrap:
        expr = item.wrap.replace("{lookup}", expr)
    return expr


def _accessor_prefixes(profile: LocaleProfile) -> List[str]:
    """
    Generates a list of unique prefixes used by the localization accessor functions
    (e.g., 'print(', 'my_func.').
    """
    prefixes = []
    for template in (profile.accessor_plain, profile.accessor_with_args):
        prefix = (template or "").split("{key}")[0]
        if prefix and prefix not in prefixes:
            prefixes.append(prefix)
    return prefixes


def _key_used(profile: LocaleProfile, code: str, key: str) -> bool:
    """
    Checks if a specific localization key is already used in the code via any known accessor prefix.
    """
    return any(prefix + key + quote in code for prefix in _accessor_prefixes(profile) for quote in "\"'")


def deterministic(profile: LocaleProfile, code: str, items: Iterable[Item], python: bool = False,
                  ext: str = "") -> InjectResult:
    """
    Replaces each item's exact source by its lookup. A source found more than once is replaced
    everywhere only in Python, when every occurrence is a string literal the extraction could pick
    (none inside a log call, a docstring or a longer literal): the same text gets the same key.

    :param profile: The localization profile containing accessor information.
    :param code: The source code string to process.
    :param items: An iterable of extracted localization items.
    :param python: Flag indicating if the code is Python.
    :param ext: The file extension.
    :return: An InjectResult containing the modified code, applied keys, and leftovers.
    """
    result = InjectResult(code=code)
    ext = ext or ("py" if python else "")
    if ext in ("html", "htm"):
        return _by_position(profile, code, items, ext)
    items = list(items)
    template_only: Set[str] = set()
    if profile.template_ext and ext in JS_LIKE:
        from ai.modules.localize.extract import inline_templates
        spans = inline_templates(code)
        if spans:
            # Angular inline templates first, by position; a bare template text (no quotes) is never
            # looked for in the rest of the file, where it could be part of a name (Cancel, onCancel)
            inline = _by_position(profile, code, items, ext, spans)
            result.code = inline.code
            template_only = {i.key for i in items if i.source[:1] not in "'\"`"}
            result.leftovers = [i for i in inline.leftovers if i.key in template_only]
            result.applied = [k for k in inline.applied if k in template_only]
    # longest first: a short literal may be part of a longer one
    for item in sorted(items, key=lambda i: len(i.source), reverse=True):
        if item.key in template_only:
            continue
        count = result.code.count(item.source)
        if count == 1 or (count > 1 and ext and _all_literals(profile, result.code, item.source, count, ext)):
            result.code = result.code.replace(item.source, lookup_expression(profile, item))
            result.applied.append(item.key)
        elif count == 0 and _key_used(profile, result.code, item.key):
            result.applied.append(item.key)       # done already (same key for two literals)
        else:
            result.leftovers.append(item)
    return result


def _by_position(profile: LocaleProfile, code: str, items: Iterable[Item], ext: str,
                 within: Optional[List[Tuple[int, int]]] = None) -> InjectResult:
    """
    Templates: the scanner gives each text's offset, so every literal with an item's source is
    replaced where it is (the same text gets the same key), and nothing else in the file is touched.
    ``within``: only the literals inside these spans (the inline templates of a TS file).

    :param profile: The localization profile.
    :param code: The source code.
    :param items: Extracted localization items.
    :param ext: The file extension.
    :param within: Optional list of spans to restrict replacement to.
    :return: An InjectResult.
    """
    from ai.modules.localize.extract import index_literals
    result = InjectResult(code=code)
    by_source = {source: item for item in items for source in [item.source] + list(item.also)}
    spans = []
    for literal in index_literals(profile, code, ext) or []:
        if within is not None and not any(a <= literal.start < b for a, b in within):
            continue
        item = by_source.get(literal.source)
        if item is not None and literal.start >= 0:
            spans.append((literal.start, literal.start + len(literal.source), item, literal.wrap))
    for start, end, item, wrap in sorted(spans, key=lambda s: s[0], reverse=True):
        # each place keeps its own form: {{ lookup }} for a text, [title]="lookup" for an attribute
        result.code = result.code[:start] + lookup_expression(profile, replace(item, wrap=wrap)) + result.code[end:]
    done = {item.key for _, _, item, _ in spans}
    for item in items:
        if item.key in done or _key_used(profile, code, item.key):
            if item.key not in result.applied:
                result.applied.append(item.key)
        else:
            result.leftovers.append(item)
    return result


def _all_literals(profile: LocaleProfile, code: str, source: str, count: int, ext: str = "py") -> bool:
    """
    Checks if the count of a specific literal source matches the expected count across all
    literals found in the code for the given extension.
    """
    from ai.modules.localize.extract import index_literals
    try:
        literals = index_literals(profile, code, ext)
    except SyntaxError:
        return False
    if literals is None:
        return False
    return sum(1 for lit in literals if lit.source == source) == count


def apply_edits(code: str, edits: Any) -> Tuple[str, List[str]]:
    """
    Applies {old, new} edits whose ``old`` occurs exactly once; returns (code, problems).

    :param code: The original code string.
    :param edits: A structure containing edit instructions.
    :return: A tuple containing the modified code and a list of problems encountered.
    """
    problems: List[str] = []
    if isinstance(edits, dict):
        edits = edits.get("edits", [])
    for edit in edits if isinstance(edits, list) else []:
        old = edit.get("old") if isinstance(edit, dict) else None
        new = edit.get("new") if isinstance(edit, dict) else None
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            problems.append(_t("error.edit_missing_old_new"))
            continue
        count = code.count(old)
        if count != 1:
            problems.append(_t("warn.edit_old_count_mismatch", count=count, old=old[:60]))
            continue
        code = code.replace(old, new, 1)
    return code, problems


# --------------------------------------------------------------------------- helper

def insert_helper(profile: LocaleProfile, code: str, namespace: str, rel: str = "") -> str:
    """
    Adds the import and the lookup helper after the file's last import that comes before the first
    def or class, or before the first statement that already uses the accessor (Python). Code
    between imports, like a sys.path change the later imports need, stays above the helper.

    :param profile: The localization profile.
    :param code: The source code.
    :param namespace: The namespace for the helper function.
    :param rel: The relative path for the helper import.
    :return: The code string with the helper inserted.
    """
    if profile.has_helper(code) or not profile.helper_code:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:                         # not Python: place it by lines
        return _insert_helper_by_lines(profile, code, namespace, rel)
    lines = code.splitlines(keepends=True)
    accessor = profile.accessor_plain.split("{key}")[0]
    insert_at = import_at = 0
    for index, node in enumerate(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            break
        if index == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            insert_at = node.end_lineno           # module docstring (it may mention the accessor)
            continue
        if accessor and accessor in "".join(lines[node.lineno - 1:node.end_lineno]):
            break
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            insert_at = import_at = node.end_lineno
        elif any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(node)):
            insert_at = node.end_lineno           # a try/if around imports
    if profile.helper_import and profile.helper_import not in code and import_at and import_at < insert_at:
        # the import joins the plain imports; the helper still goes after the try/if
        lines.insert(import_at, profile.helper_import + "\n")
        code = "".join(lines)
        insert_at += 1
    head, rest = lines[:insert_at], lines[insert_at:]
    if head and not head[-1].endswith("\n"):
        head[-1] += "\n"
    block: List[str] = []
    if profile.helper_import and profile.helper_import not in code:
        block.append(profile.helper_import + "\n")
    while rest and not rest[0].strip():
        rest = rest[1:]
    if head or block:
        block += ["\n", "\n"]
    block.append(profile.helper_for(namespace) + "\n")
    if rest:
        block += ["\n", "\n"]
    return "".join(head + block + rest)


_LEADING_RE = re.compile(r"^\s*(use |import |using |#include|package |mod |extern crate |#!\[|from \S+ import )")


def _bracket_depth(line: str) -> int:
    """Calculates the nesting depth of brackets ({, (, [) minus closing brackets)."""
    return sum(line.count(c) for c in "({[") - sum(line.count(c) for c in ")}]")


def _insert_helper_by_lines(profile: LocaleProfile, code: str, namespace: str, rel: str = "") -> str:
    """
    Languages without a syntax tree here: after the last leading import-like line (``use``,
    ``import``, ``using``...; ``helper.after`` in the profile to choose), before the first other
    code. Comments and blank lines between imports are skipped over.

    :param profile: The localization profile.
    :param code: The source code.
    :param namespace: The namespace for the helper function.
    :param rel: The relative path for the helper import.
    :return: The code string with the helper inserted.
    """
    lines = code.splitlines(keepends=True)
    rx = re.compile(profile.helper_after) if profile.helper_after else _LEADING_RE
    insert_at, in_block = 0, False
    for idx, line in enumerate(lines):
        if idx < insert_at:
            continue                            # the rest of a statement spanning several lines
        stripped = line.strip()
        if in_block:
            if "*/" in stripped:
                in_block = False
            continue
        if stripped.startswith("/*"):
            in_block = "*/" not in stripped
            continue
        if not stripped or stripped.startswith("//") or stripped.startswith("#["):
            continue
        if rx.match(line):
            insert_at = idx + 1
            depth = _bracket_depth(line)
            while insert_at < len(lines) and (depth > 0 or (
                    lines[insert_at - 1].rstrip().endswith((",", "{"))
                    and not lines[insert_at - 1].rstrip().endswith(";"))):
                depth += _bracket_depth(lines[insert_at])
                insert_at += 1                  # a use/import spanning several lines
            continue
        break
    head, rest = lines[:insert_at], lines[insert_at:]
    block = []
    helper_import = profile.import_for(rel) if rel else profile.helper_import
    if helper_import and helper_import not in code:
        block.append(helper_import + "\n")
    while rest and not rest[0].strip():
        rest = rest[1:]
    if head or block:
        block.append("\n")
    block.append(profile.helper_for(namespace) + "\n")
    if rest:
        block.append("\n")
    return "".join(head + block + rest)


_CLASS_RE = re.compile(r"^(export\s+)?(default\s+)?(abstract\s+)?class\s+\w+[^{]*\{[ \t]*$", re.M)


def add_member(profile: LocaleProfile, code: str) -> str:
    """
    Adds ``templates.member`` (``protected readonly t = t;``) as the first member of the file's
    component class (the first class after ``@Component``, else the first exported class), so
    its template can call the helper. Unchanged when it is there already or no class is found.

    :param profile: The localization profile.
    :param code: The source code.
    :return: The code string with the member added or unchanged.
    """
    member = profile.template_member
    if not member or (profile.template_member_detect and profile.template_member_detect in code):
        return code
    decorator = code.find("@Component")
    match = _CLASS_RE.search(code, decorator if decorator >= 0 else 0) or _CLASS_RE.search(code)
    if not match:
        return code
    after = match.end() + 1
    rest = code[after:]
    following = next((line for line in rest.splitlines() if line.strip()), "")
    indent = following[: len(following) - len(following.lstrip())] or "  "
    if following.strip().startswith("}"):
        indent += "  "
    return code[:after] + indent + member + "\n" + ("\n" if following.strip() and not following.strip().startswith("}") else "") + rest


def template_shadows(profile: LocaleProfile, code: str) -> Optional[str]:
    """
    The accessor's name when the template declares a variable with it (``@for (t of ...)``,
    ``@let t = ...``, ``let t`` in ``*ngFor``, ``as t``): lookups inside would call that variable.

    :param profile: The localization profile.
    :param code: The source code.
    :return: The shadowed variable name, or None if none is found.
    """
    for name in profile.accessor_calls():
        n = re.escape(name)
        if re.search(rf"@for\s*\(\s*{n}\s+of\b|@let\s+{n}\s*=|\blet\s+{n}\b|\bas\s+{n}\b|;\s*{n}\s*=\s*\$", code):
            return name
    return None


# --------------------------------------------------------------------------- module level (TS/JS)

_TOP_DECL_RE = re.compile(r"^(export\s+)?(const|let|var)\s")


def module_level_spans(code: str) -> List[Tuple[int, int]]:
    """
    TS/JS: the spans of the parts of top-level ``const``/``let``/``var`` statements that run when
    the module is imported (function bodies inside them are left out: they run later). A lookup
    there would run before the texts are loaded, and always give the built-in language.

    :param code: The source code string.
    :return: A list of (start, end) character offsets for top-level execution spans.
    """
    spans, offset = [], 0
    lines = code.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        line = lines[i]
        if not _TOP_DECL_RE.match(line):
            offset += len(line)
            i += 1
            continue
        start, depth, j, end = offset, 0, i, offset
        while j < len(lines):
            text = lines[j]
            depth += sum(text.count(c) for c in "([{") - sum(text.count(c) for c in ")]}")
            end += len(text)
            j += 1
            if depth <= 0 and (text.rstrip().endswith(";") or j >= len(lines) or not lines[j].startswith((" ", "\t", ")", "]", "}"))):
                break
        cursor = start
        for lazy_start, lazy_end in _function_bodies(code[start:end]):
            if start + lazy_start > cursor:
                spans.append((cursor, start + lazy_start))
            cursor = max(cursor, start + lazy_end)
        if cursor < end:
            spans.append((cursor, end))
        offset, i = end, j
    return spans


def _function_bodies(statement: str) -> List[Tuple[int, int]]:
    """
    The function bodies in a JS/TS statement, in order, outermost only: an arrow's body (a
    block, or an expression up to the next comma or closing bracket), and a ``{`` block right
    after ``)`` or ``): Type`` (``function f() {``, a method ``label() {``).

    :param statement: The code segment containing the function definitions.
    :return: A list of (start, end) character offsets for each function body.
    """
    from ai.modules.localize.clike_literals import tokenize
    tokens = tokenize(statement, "ts")
    bodies: List[Tuple[int, int]] = []

    def matching(k: int) -> int:
        """Finds the closing token matching the opening token at index k."""
        depth = 0
        for m in range(k, len(tokens)):
            depth += (tokens[m].kind == "open") - (tokens[m].kind == "close")
            if depth == 0:
                return m
        return len(tokens) - 1

    k = 0
    while k < len(tokens):
        tok = tokens[k]
        arrow = tok.text == ">" and k and tokens[k - 1].text == "=" and tokens[k - 1].end == tok.start
        block = tok.kind == "open" and tok.text == "{" and _after_parameters(tokens, k)
        if arrow and k + 1 < len(tokens):
            first = k + 1
            if tokens[first].kind == "open" and tokens[first].text == "{":
                last = matching(first)
            else:                                      # expression body: to a comma or a close
                depth, last = 0, first
                for m in range(first, len(tokens)):
                    if tokens[m].kind == "open":
                        depth += 1
                    elif tokens[m].kind == "close":
                        if depth == 0:
                            break
                        depth -= 1
                    elif depth == 0 and (tokens[m].kind == "comma" or tokens[m].text == ";"):
                        break
                    last = m
            bodies.append((tokens[first].start, tokens[last].end))
            k = last + 1
            continue
        if block:
            last = matching(k)
            bodies.append((tok.start, tokens[last].end))
            k = last + 1
            continue
        k += 1
    return bodies


def _after_parameters(tokens, k: int) -> bool:
    """
    Checks if token k (a ``{``) follows a parameter list: ``)`` or ``): Type``.

    :param tokens: Token list.
    :param k: Index of the opening brace token.
    :return: True if the brace follows a parameter list, False otherwise.
    """
    m = k - 1
    while m >= 0 and tokens[m].kind in ("word", "other") and tokens[m].text not in (")", ":", "=", ";"):
        m -= 1                                         # a return type: Promise<string>, x is Y
    if m >= 0 and tokens[m].text == ":":
        m -= 1
    return m >= 0 and tokens[m].kind == "close" and tokens[m].text == ")"


def module_level_items(code: str, items: Iterable[Item]) -> List[Item]:
    """
    The items whose literal sits (somewhere) where a top-level statement runs on import: see
    module_level_spans.

    :param code: The source code.
    :param items: All extracted localization items.
    :return: A list of items whose source appears in a module-level execution span.
    """
    spans = module_level_spans(code)
    out = []
    for item in items:
        at = code.find(item.source)
        while at >= 0:
            if any(s <= at < e for s, e in spans):
                out.append(item)
                break
            at = code.find(item.source, at + 1)
    return out


# --------------------------------------------------------------------------- revert

_PLACEHOLDER = re.compile(r"\{\}|\}\}|\{(\w+)((?:![rsa])?(?::[^{}]*)?)\}")


def _accessor_names(profile: LocaleProfile) -> Set[str]:
    """
    Extracts the base function names used for the accessor (e.g., 't' from '_t').

    :param profile: The localization profile.
    :return: A set of accessor function names.
    """
    names = set()
    for prefix in _accessor_prefixes(profile):
        match = re.search(r"([A-Za-z_]\w*)\(\s*[\"']?$", prefix)
        if match:
            names.add(match.group(1))
    return names


def _literal(text: str, args: Dict[str, str]) -> str:
    """
    Python source for ``text`` (a catalog value) with its placeholders filled by ``args``
    (name -> expression source): a plain literal, or an f-string.

    :param text: The base localized text.
    :param args: Dictionary mapping placeholder names to expression sources.
    :return: The resulting Python string literal (f-string or quoted string).
    """
    exprs = " ".join(args.values())
    quote = next((q for q in ('"', "'") if q not in exprs), '"""')

    def escape(part: str) -> str:
        """Escapes characters within a string literal."""
        part = part.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")
        return part.replace(quote, "\\" + quote) if len(quote) == 1 else part

    if not args:
        return quote + escape(text) + quote

    def fill(match: "re.Match[str]") -> str:
        """Replaces placeholder markers with the corresponding expression source."""
        if not match.group(1):
            return match.group(0)            # {{ and }} stay escaped in the f-string
        return "{" + args.get(match.group(1), match.group(1)) + match.group(2) + "}"

    pieces, last = [], 0
    for match in _PLACEHOLDER.finditer(text):
        pieces += [escape(text[last:match.start()]), fill(match)]
        last = match.end()
    pieces.append(escape(text[last:]))
    return "f" + quote + "".join(pieces) + quote


def _offsets(code: str) -> List[int]:
    """Calculates the starting byte offset for every line in the code."""
    starts, total = [0], 0
    for line in code.splitlines(True):
        total += len(line)
        starts.append(total)
    return starts


def _span(code: str, starts: List[int], node: ast.AST) -> Tuple[int, int]:
    """
    Calculates the character offsets (UTF-8 bytes) for an AST node.

    :param code: The source code.
    :param starts: List of line start offsets.
    :param node: The AST node.
    :return: A tuple (start_offset, end_offset).
    """
    lines = code.splitlines(True)

    def at(lineno: int, col: int) -> int:
        """Calculates the absolute byte offset for a given line and column."""
        return starts[lineno - 1] + len(lines[lineno - 1].encode("utf-8")[:col].decode("utf-8"))
    return at(node.lineno, node.col_offset), at(node.end_lineno, node.end_col_offset)


def revert_python(profile: LocaleProfile, code: str, key: str, text: str) -> Tuple[str, List[str]]:
    """
    Puts the literal back where the code looks ``key`` up: ``_t("k", name=expr)`` becomes the
    catalog text ``text`` as a literal (an f-string with ``{expr}`` when it has placeholders).
    Edge strings joined to the lookup (``("\\n" + _t("k"))``) are merged into the literal.
    Returns the new code and the literals written (empty: the key is not looked up).

    :param profile: The localization profile.
    :param code: The source code.
    :param key: The localization key to revert.
    :param text: The literal text from the catalog.
    :return: A tuple containing the modified code and a list of written literals.
    """
    tree = ast.parse(code)
    names = _accessor_names(profile)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    starts = _offsets(code)
    edits, written = [], []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == key):
            continue
        func = node.func
        if not ((isinstance(func, ast.Name) and func.id in names) or
                (isinstance(func, ast.Attribute) and func.attr in names)):
            continue
        args = {kw.arg: ast.get_source_segment(code, kw.value) for kw in node.keywords if kw.arg}
        target, lead, trail = node, "", ""
        parent = parents.get(node)
        # ("lead" + _t(...) + "trail"): constant strings around the lookup join the literal
        while isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Add):
            other = parent.right if parent.left is target else parent.left
            if not (isinstance(other, ast.Constant) and isinstance(other.value, str)):
                break
            if parent.left is target:
                trail += other.value
            else:
                lead = other.value + lead
            target, parent = parent, parents.get(parent)
        escaped = lambda s: s.replace("{", "{{").replace("}", "}}") if args else s
        literal = _literal(escaped(lead) + text + escaped(trail), args)
        start, end = _span(code, starts, target)
        # drop the parentheses the inject put around the joined edges
        # (not a call's own parentheses: print("\n" + _t(...)))
        before = code[:start - 1].rstrip()[-1:]
        if (target is not node and code[start - 1:start] == "(" and code[end:end + 1] == ")"
                and not (before.isalnum() or before in "_)]\"'")):
            start, end = start - 1, end + 1
        edits.append((start, end, literal))
        written.append(literal)
    for start, end, literal in sorted(edits, reverse=True):
        code = code[:start] + literal + code[end:]
    return code, written


_STR_METHODS = {"startswith", "endswith", "split", "rsplit", "partition", "rpartition", "find", "rfind",
                "index", "rindex", "replace", "removeprefix", "removesuffix", "count"}
_PATH_CALLS = {"open", "join", "save", "Path", "exists", "isfile", "makedirs", "mkdir", "write_text"}


def data_uses(profile: LocaleProfile, code: str) -> List[Tuple[str, str]]:
    """
    Python only: lookups whose value the code uses as data rather than shows, (key, how):
    compared (``==``, ``in``), searched or split (``startswith``...), or made into a path. The
    translated text breaks such code in another language. Two lookups compared with each other
    are left out (the same text on both sides).

    :param profile: The localization profile.
    :param code: The source code.
    :return: A list of tuples (key, description_of_usage).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    names = _accessor_names(profile)

    def key_of(node: ast.AST) -> Optional[str]:
        """Extracts the localization key from a call node if it matches an accessor."""
        if (isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            func = node.func
            if (isinstance(func, ast.Name) and func.id in names) or \
                    (isinstance(func, ast.Attribute) and func.attr in names):
                return node.args[0].value
        return None

    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found: List[Tuple[str, str]] = []
    for node in ast.walk(tree):
        key = key_of(node)
        if key is None:
            continue
        child, parent = node, parents.get(node)
        while isinstance(parent, (ast.BinOp, ast.JoinedStr, ast.FormattedValue)):
            child, parent = parent, parents.get(parent)     # "x" + _t(...) is still the same value
        how = None
        if isinstance(parent, ast.Compare):
            sides = [parent.left] + list(parent.comparators)
            if not all(key_of(side) is not None for side in sides):
                how = _t("data_uses.the_code_compares_it")
        elif isinstance(parent, ast.Call) and child is not parent.func:
            func = parent.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in _STR_METHODS:
                how = _t("data_uses.the_code_searches_text_with_it", name=name)
            elif name in _PATH_CALLS:
                how = _t("data_uses.the_code_part_of_a_file_path", name=name)
        elif isinstance(parent, ast.Attribute) and parent.attr in _STR_METHODS:
            how = _t("data_uses.the_code_searches_text_with_it_attr", attr=parent.attr)
        if how and (key, how) not in found:
            found.append((key, how))
    return found


_TS_SEARCH = r"(?:startsWith|endsWith|includes|indexOf|lastIndexOf|split|replace|replaceAll|match|search)"
_TS_STORE = r"(?:setItem|getItem|removeItem|querySelector|querySelectorAll|getElementById|navigate|fetch)"


def data_uses_clike(profile: LocaleProfile, code: str) -> List[Tuple[str, str]]:
    """
    TS/JS (by pattern, no syntax tree): lookups whose value the code compares (``=== t('k')``),
    searches with (``.startsWith(t('k'))``, ``t('k').split``) or uses as a storage key, a selector
    or a URL. The translated text breaks such code in another language.

    :param profile: The localization profile.
    :param code: The source code.
    :return: A list of tuples (key, description_of_usage).
    """
    found: List[Tuple[str, str]] = []
    for prefix in _accessor_prefixes(profile):
        call = re.escape(prefix) + r"([A-Za-z0-9_.]+)['\"][^()]*(?:\([^()]*\)[^()]*)*\)"
        bare = call.replace("([A-Za-z0-9_.]+)", "[A-Za-z0-9_.]+")
        text = re.sub(r"(?<![\w.])" + bare + r"\s*(?:===|!==|==|!=)\s*" + bare, "", code)   # lookup vs lookup
        checks = [
            (r"(?:===|!==|==|!=)\s*(?<![\w.])" + call, _t("data_uses.the_code_compares_it")),
            (r"(?<![\w.])" + call + r"\s*(?:===|!==|==|!=)", _t("data_uses.the_code_compares_it")),
            (r"\." + _TS_SEARCH + r"\(\s*(?<![\w.])" + call, _t("data_uses_clike.the_code_searches_text_with_it_pattern")),
            (r"(?<![\w.])" + call + r"\s*\.\s*" + _TS_SEARCH + r"\(", _t("data_uses_clike.the_code_searches_text_with_it_pattern")),
            (r"\b" + _TS_STORE + r"\(\s*(?<![\w.])" + call, _t("data_uses_clike.used_as_a_key_a_selector_or_a_url")),
            (r"\bcase\s+(?<![\w.])" + call, _t("data_uses.the_code_compares_it")),
        ]
        for pattern, how in checks:
            for match in re.finditer(pattern, text):
                key = match.group(1)
                if (key, how) not in found:
                    found.append((key, how))
    return found


# --------------------------------------------------------------------------- checks

def used_keys(profile: LocaleProfile, code: str) -> List[str]:
    """
    Scans the code to find all localization keys that are explicitly called using the accessor.

    :param profile: The localization profile.
    :param code: The source code.
    :return: A list of unique keys found in the code.
    """
    keys: List[str] = []
    for prefix in _accessor_prefixes(profile):
        keys += [k for k in re.findall(r"(?<![\w.])" + re.escape(prefix) + r"([A-Za-z0-9_.]+)[\"']", code) if k not in keys]
    return keys


def check_code(profile: LocaleProfile, code: str, rel: str, keys: Iterable[str],
               original: str = "") -> Optional[str]:
    """
    Performs final checks on the injected code to ensure it is valid and uses only known keys.

    :param profile: The localization profile.
    :param code: The code after injection.
    :param rel: The relative path of the file.
    :param keys: Keys explicitly used in the original code.
    :param original: The original code string (used for checking data usage).
    :return: An error message string if checks fail, or None if successful.
    """
    if rel.endswith(".py"):
        try:
            compile(code, rel, "exec")
        except SyntaxError as e:
            return _t("error.code_syntax_error", msg=e.msg, lineno=e.lineno)
    known = set(keys) | set(used_keys(profile, original))
    unknown = sorted({k for k in used_keys(profile, code) if k not in known})
    if unknown:
        return _t("error.unknown_keys_in_code", unknown=', '.join(unknown[:5]))
    return None


def helper_dependencies(profile) -> Set[str]:
    """
    Python only: the files (relative to the profile's src) that the helper's imports load at import
    time, the helper's own module included. Such a file can't use the helper: importing it would
    go round in a circle (the locale service needs it to start). Empty for other languages.

    :param profile: The localization profile.
    :return: A set of relative file paths that must be loaded at import time.
    """
    if "py" not in profile.ext:
        return set()
    root = profile.source_root
    base = os.path.dirname(root)                  # where the top package (src's folder) is importable
    found: Set[str] = set()

    def module_files(module: str) -> List[str]:
        """Finds all potential .py or __init__.py files corresponding to a module path."""
        files, parts = [], module.split(".")
        for i in range(1, len(parts) + 1):        # importing a.b.c runs a/__init__ and a/b/__init__ first
            stem = os.path.join(base, *parts[:i])
            for candidate in (os.path.join(stem, "__init__.py"), stem + ".py"):
                if os.path.isfile(candidate):
                    files.append(candidate)
                    break
        return files

    def top_level_imports(path: str) -> Iterable[str]:
        """Parses a file to yield all modules imported at the top level."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (OSError, SyntaxError, ValueError):
            return
        package = os.path.relpath(os.path.dirname(path), base).replace(os.sep, ".")
        stack = list(tree.body)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue                              # runs later, not at import time
            if isinstance(node, ast.Import):
                yield from (a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    parts = package.split(".")
                    prefix = ".".join(parts[:len(parts) - node.level + 1])
                    module = f"{prefix}.{node.module}" if node.module else prefix
                else:
                    module = node.module or ""
                yield module
                yield from (f"{module}.{a.name}" for a in node.names)   # submodules imported by name
            else:
                stack.extend(ast.iter_child_nodes(node))

    todo = []
    for line in (profile.helper_import or "").splitlines():
        match = re.match(r"\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", line)
        if match:
            todo.extend(module_files(match.group(1) or match.group(2)))
    while todo:
        path = os.path.abspath(todo.pop())
        if path in found or not path.startswith(os.path.abspath(root) + os.sep):
            continue
        found.add(path)
        for module in top_level_imports(path):
            todo.extend(module_files(module))
    return {os.path.relpath(p, root).replace(os.sep, "/") for p in found}


def standalone_script(profile, code: str) -> bool:
    """
    Python: a file with a ``__main__`` block that imports nothing from the project (src's package,
    or a relative import). It may run on its own, as a child process without the project on the
    path: the helper's import would be its first dependency on the project, so it is left alone.

    :param profile: The localization profile.
    :param code: The source code.
    :return: True if the script is standalone, False otherwise.
    """
    if "__main__" not in code:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    package = os.path.basename(os.path.normpath(profile.source_root))
    has_main = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").split(".")[0] == package):
            return False
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == package for a in node.names):
            return False
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "__name__":
            has_main = True
    return has_main