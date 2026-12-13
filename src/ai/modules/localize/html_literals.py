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
    """
    Index just after the ``}}`` closing the interpolation whose ``{{`` is at i.

    :param code: The source code string.
    :param i: The starting index of the interpolation "{{".
    :return: The index immediately following the closing "}}".
    """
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
    """
    Index just after the header of a control-flow block starting at i (``@if (x) {``).

    :param code: The source code string.
    :param i: The starting index of the block keyword (e.g., "@if").
    :param word: The specific block keyword found (e.g., "if", "let").
    :return: The index immediately following the block header structure.
    """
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
    """
    An interpolation's expression as a placeholder argument: pipes need parentheses there.

    :param expr: The raw expression string from the interpolation.
    :return: The expression string, wrapped in parentheses if it contains pipes.
    """
    expr = expr.strip()
    return f"({expr})" if _PIPE_RE.search(expr) else expr


def _binding(name: str) -> str:
    """
    Converts a CSS/HTML attribute name into a binding format suitable for Angular.

    :param name: The original attribute name.
    :return: The binding string (e.g., 'attr.aria-label' or 'title').
    """
    return f"attr.{name}" if "-" in name else name


class _Scanner:
    """
    Scans HTML template code to extract text literals and attribute bindings that can be localized.
    """
    def __init__(self, code: str, skip_calls: Iterable[str], attributes: Iterable[str],
                 text_wrap: str = TEXT_WRAP):
        """
        Initializes the scanner.

        :param code: The full HTML template source code.
        :param skip_calls: A list of function/method names to ignore during string literal scanning.
        :param attributes: A list of HTML attributes to check for text content.
        :param text_wrap: The placeholder string used to replace localized text.
        """
        self.code = code
        self.skip = list(skip_calls)
        self.attributes = {a.lower() for a in attributes}
        self.text_wrap = text_wrap
        self.lines = code.splitlines()
        self.out: List[Literal] = []

    # ---------------------------------------------------------------- helpers
    def _line(self, offset: int) -> Tuple[int, str]:
        """
        Determines the line number and a snippet of the line containing the given offset.

        :param offset: The character offset in the source code.
        :return: A tuple containing (line_number, line_usage_snippet).
        """
        line_no = self.code.count("\n", 0, offset) + 1
        usage = self.lines[line_no - 1].strip() if line_no - 1 < len(self.lines) else ""
        return line_no, usage[:160]

    def _strings(self, expr: str, base: int) -> None:
        """
        Finds string literals within an expression (offset ``base`` in the file) that may contain text.

        :param expr: The raw expression string containing potential literals.
        :param base: The starting offset of the expression in the file.
        """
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
        """
        Parses a segment of code into alternating text runs and interpolation expressions.

        :param start: The starting character index of the segment.
        :param end: The ending character index of the segment.
        :return: A list of tuples, where each tuple is ('text'/'expr', raw_content, offset).
        """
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
        """
        Creates a Literal object from a sequence of text and expression parts, or returns None if no words are found.

        :param parts: The list of ('text'/'expr', raw, offset) tuples from _parts.
        :param source: The source code segment containing the literal.
        :param start: The starting offset of the segment in the file.
        :param wrap: The replacement string template (e.g., "{{ {lookup} }}").
        :return: A Literal object if text is present, otherwise None.
        """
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
        """
        Processes a segment of code (text or attribute value) to extract literals or string literals from expressions.

        :param start: The starting index of the segment.
        :param end: The ending index of the segment.
        """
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
        """
        Reads the tag starting at index i, processes its attributes, and returns the index immediately after the tag.

        :param i: The starting index of the tag.
        :return: The index in the code following the processed tag.
        """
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
        """
        Processes a single attribute match found within a tag.

        :param a: The regex match object for the attribute.
        """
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
        """
        Executes the main scanning loop over the entire code content.

        :return: A sorted list of all found Literal objects.
        """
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
    """
    Extracts all potential text literals from an Angular template string.

    :param code: The HTML template content to scan.
    :param skip_calls: Optional list of calls to ignore when scanning string literals within expressions.
    :param attributes: Optional list of specific attributes to check for text content.
    :param text_wrap: The placeholder string used for localization replacement.
    :return: A list of Literal objects representing the extractable texts.
    """
    return _Scanner(code, skip_calls or [], TEXT_ATTRIBUTES if attributes is None else attributes,
                    text_wrap).run()