"""
Texts of HTML templates (Angular), found with a small scanner. It yields the same ``Literal``
objects as ``python_literals``, each with its offset in the file, so inject replaces them by
position.

What it finds:

- text between tags, cut at every tag, comment and control-flow block (``@if (...) {``,
  ``} @else {``, ``@for``, ``@switch``/``@case``, ``@defer``, ``@let ...;``); interpolations
  inside a text (``Hello {{ user.name }}``) become placeholders, and the text is replaced by
  ``{{ lookup }}``; whitespace runs read as one space, as Angular renders them;
- static text attributes (``title``, ``placeholder``, ``aria-label``, ``alt``...): the attribute
  becomes a binding, ``[title]="lookup"`` (``[attr.aria-label]`` for dashed names);
- string literals inside expressions: interpolations with no text around them
  (``{{ busy ? 'Processing' : 'Ready' }}``) and property bindings (``[title]="'Save'"``); not in
  event handlers, structural directives, ``@if``/``@for`` conditions or class/style bindings.

``<script>``/``<style>`` contents and ``<!-- -->`` comments are skipped.
"""

import html
import re
from typing import Iterable, List, Optional, Tuple

from ai.modules.localize import clike_literals as cl
from ai.modules.localize.python_literals import Literal

HTML = {"html", "htm"}
TEXT_ATTRIBUTES = ["title", "placeholder", "aria-label", "aria-description", "aria-placeholder",
                   "aria-roledescription", "alt", "label"]
TEXT_WRAP = "{{ {lookup} }}"
SKIP_TAGS = {"script", "style"}
_NO_SCAN_BINDINGS = re.compile(r"^(class|style|ngClass|ngStyle|ngSwitch|ngSwitchCase|ngIf|ngFor|ngForOf"
                               r"|routerLink|formControlName|ngModel|id|name|type|href|src)(\.|$)")

_TAG_RE = re.compile(r"<(/?)([A-Za-z][\w:.-]*)")
_ATTR_RE = re.compile(r"""\s*([^\s"'>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?""")
_BLOCK_RE = re.compile(r"@(else\s+if|if|else|for|switch|case|default|defer|placeholder|loading|error|empty|let)\b")
_LETTERS_RE = re.compile(r"[^\W\d_]", re.UNICODE)
_PIPE_RE = re.compile(r"(?<![|])\|(?![|])")


def _interpolation_end(code: str, i: int) -> int:
    """Index just after the ``}}`` closing the interpolation whose ``{{`` is at i."""
    j = i + 2
    while j < len(code):
        if code[j] in "\"'`":
            j = cl._quoted_end(code, j, code[j])
            continue
        if code.startswith("}}", j):
            return j + 2
        j += 1
    return len(code)


def _block_end(code: str, i: int, word: str) -> int:
    """Index just after the header of a control-flow block starting at i (``@if (x) {``)."""
    j = i + 1 + len(word)
    if word == "let":
        end = code.find(";", j)
        return len(code) if end < 0 else end + 1
    while j < len(code) and code[j].isspace():
        j += 1
    if j < len(code) and code[j] == "(":
        depth = 0
        while j < len(code):
            ch = code[j]
            if ch in "\"'`":
                j = cl._quoted_end(code, j, ch)
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
    while j < len(code) and code[j].isspace():
        j += 1
    if j < len(code) and code[j] == "{":
        j += 1
    return j


def _expression(expr: str) -> str:
    """An interpolation's expression as a placeholder argument: pipes need parentheses there."""
    expr = expr.strip()
    return f"({expr})" if _PIPE_RE.search(expr) else expr


def _binding(name: str) -> str:
    return f"attr.{name}" if "-" in name else name


class _Scanner:
    def __init__(self, code: str, skip_calls: Iterable[str], attributes: Iterable[str],
                 text_wrap: str = TEXT_WRAP):
        self.code = code
        self.skip = list(skip_calls)
        self.attributes = {a.lower() for a in attributes}
        self.text_wrap = text_wrap
        self.lines = code.splitlines()
        self.out: List[Literal] = []

    # ---------------------------------------------------------------- helpers
    def _line(self, offset: int) -> Tuple[int, str]:
        line_no = self.code.count("\n", 0, offset) + 1
        usage = self.lines[line_no - 1].strip() if line_no - 1 < len(self.lines) else ""
        return line_no, usage[:160]

    def _strings(self, expr: str, base: int) -> None:
        """String literals inside an expression (offset ``base`` in the file) that may be text."""
        tokens = cl.tokenize(expr, "ts")
        depth = 0
        for idx, tok in enumerate(tokens):     # a pipe's name and arguments ('MMM d, HH:mm') are not text
            depth += (tok.kind == "open") - (tok.kind == "close")
            if depth == 0 and cl._is(tok, "|") and not any(
                    0 <= n < len(tokens) and cl._is(tokens[n], "|") and abs(tokens[n].start - tok.start) == 1
                    for n in (idx - 1, idx + 1)):
                expr = expr[:tok.start]
                break
        for lit in cl.index(expr, "ts", self.skip):
            if lit.exprs:
                continue                       # a template literal with ${}: left to the code
            lit.start += base
            lit.line, lit.usage = self._line(lit.start)
            lit.function = ""
            lit.markup = bool(re.fullmatch(r"[A-Z]{2,}[.!]?", lit.template))   # 'OK': shown, not data
            self.out.append(lit)

    def _parts(self, start: int, end: int) -> List[Tuple[str, str, int]]:
        """('text', raw, offset) and ('expr', inner, offset) parts of a text run."""
        parts, i, chunk_start = [], start, start
        while i < end:
            if self.code.startswith("{{", i):
                if chunk_start < i:
                    parts.append(("text", self.code[chunk_start:i], chunk_start))
                close = min(_interpolation_end(self.code, i), end)
                parts.append(("expr", self.code[i + 2:close - 2], i + 2))
                i = chunk_start = close
                continue
            i += 1
        if chunk_start < end:
            parts.append(("text", self.code[chunk_start:end], chunk_start))
        return parts

    def _text_literal(self, parts: List[Tuple[str, str, int]], source: str, start: int,
                      wrap: str) -> Optional[Literal]:
        """One literal for a run of text and interpolations, or None when it has no words."""
        words = "".join(html.unescape(raw) for kind, raw, _ in parts if kind == "text")
        if not _LETTERS_RE.search(words.replace("\xa0", " ")):
            return None
        has_exprs = any(kind == "expr" for kind, _, _ in parts)
        template, exprs = [], []
        for kind, raw, _ in parts:
            if kind == "text":
                text = html.unescape(raw)
                template.append(text.replace("{", "{{").replace("}", "}}") if has_exprs else text)
            else:
                template.append("\0")
                exprs.append(_expression(raw))
        text = " ".join("".join(template).split())
        line, usage = self._line(start)
        return Literal(source=source, template=text, exprs=exprs, specs=[""] * len(exprs), line=line,
                       usage=usage, wrap=wrap, markup=True, start=start)

    # ---------------------------------------------------------------- text
    def flush(self, start: int, end: int) -> None:
        segment = self.code[start:end]
        if not segment.strip():
            return
        s = start + len(segment) - len(segment.lstrip())
        e = end - (len(segment) - len(segment.rstrip()))
        parts = self._parts(s, e)
        literal = self._text_literal(parts, self.code[s:e], s, self.text_wrap)
        if literal is not None:
            self.out.append(literal)
            return
        for kind, raw, offset in parts:
            if kind == "expr":
                self._strings(raw, offset)

    # ---------------------------------------------------------------- tags
    def tag(self, i: int) -> int:
        """Reads the tag at i, handles its attributes; returns the index after it."""
        m = _TAG_RE.match(self.code, i)
        closing, name = bool(m.group(1)), m.group(2).lower()
        j = m.end()
        while j < len(self.code):
            while j < len(self.code) and self.code[j].isspace():
                j += 1
            if self.code.startswith("/>", j):
                j += 2
                break
            if j >= len(self.code) or self.code[j] == ">":
                j += 1
                break
            a = _ATTR_RE.match(self.code, j)
            if not a or a.end() == j:
                j += 1
                continue
            if not closing:
                self.attribute(a)
            j = a.end()
        if not closing and name in SKIP_TAGS:
            close = re.compile(r"</" + re.escape(name) + r"\s*>", re.I).search(self.code, j)
            j = len(self.code) if close is None else close.end()
        return j

    def attribute(self, a: "re.Match[str]") -> None:
        name = a.group(1)
        group = next((g for g in (2, 3, 4) if a.group(g) is not None), None)
        if group is None:
            return
        value, vstart = a.group(group), a.start(group)
        if name.startswith("[") and name.endswith("]"):
            inner = name[1:-1]
            if not _NO_SCAN_BINDINGS.match(inner):
                self._strings(value, vstart)
            return
        if name[:1] in "(*#@" or name.startswith("bind-") or name.startswith("on-"):
            return                                 # events, structural directives, references
        if name.lower() not in self.attributes or not value.strip():
            return
        source_start = a.start(1)
        source = self.code[source_start:a.end()]
        wrap = f'[{_binding(name)}]="{{lookup}}"'
        literal = self._text_literal(self._parts(vstart, vstart + len(value)), source, source_start, wrap)
        if literal is not None:
            self.out.append(literal)

    # ---------------------------------------------------------------- main loop
    def run(self) -> List[Literal]:
        code, n = self.code, len(self.code)
        i = text_start = 0
        while i < n:
            if code.startswith("<!--", i):
                self.flush(text_start, i)
                end = code.find("-->", i + 4)
                i = text_start = n if end < 0 else end + 3
                continue
            if code[i] == "<" and _TAG_RE.match(code, i):
                self.flush(text_start, i)
                i = text_start = self.tag(i)
                continue
            if code.startswith("{{", i):
                i = _interpolation_end(code, i)
                continue
            if code[i] == "@":
                m = _BLOCK_RE.match(code, i)
                if m:
                    self.flush(text_start, i)
                    i = text_start = _block_end(code, i, m.group(1))
                    continue
            if code[i] == "}":
                self.flush(text_start, i)
                i = text_start = i + 1
                continue
            i += 1
        self.flush(text_start, n)
        return sorted(self.out, key=lambda lit: lit.start)


def index(code: str, skip_calls: Optional[List[str]] = None, attributes: Optional[List[str]] = None,
          text_wrap: str = TEXT_WRAP) -> List[Literal]:
    """The template's texts that may be for the user, in file order."""
    return _Scanner(code, skip_calls or [], TEXT_ATTRIBUTES if attributes is None else attributes,
                    text_wrap).run()
