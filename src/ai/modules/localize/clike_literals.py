"""String literals of C-like sources (Rust, TypeScript/JavaScript, C#, Java, Go, Kotlin, C/C++...),
found with a small scanner instead of a syntax tree. It yields the same ``Literal`` objects as
``python_literals``, so the candidates, the model's answers and inject work alike.

What it understands:

- ``//`` and ``/* */`` comments (skipped);
- ``"..."`` with backslash escapes; Rust raw strings ``r"..."``/``r#"..."#`` and byte strings
  (skipped); C# verbatim ``@"..."`` and interpolated ``$"...{expr}..."``; JS/TS ``'...'`` and
  template literals with ``${expr}`` (placeholders); single quotes elsewhere are characters;
- format calls from the profile (``println!("{} files", n)``): the literal and its arguments
  become one ``Literal`` whose placeholders are the arguments, replaced as a whole on inject;
- the call each literal sits in, for ``skip_calls`` and for the model's context.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ai.modules.localize.python_literals import Literal

CLIKE = {"rs", "ts", "tsx", "js", "jsx", "mjs", "cjs", "cs", "java", "go", "kt", "kts", "swift",
         "c", "h", "cc", "cpp", "hpp", "dart", "scala", "php"}
JS_LIKE = {"ts", "tsx", "js", "jsx", "mjs", "cjs"}
CONCAT = JS_LIKE | {"cs", "java", "kt", "kts", "dart"}     # 'Paired as ' + name + ' here' is one text

_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", "'": "'", '"': '"', "`": "`", "$": "$"}
_IDENT_RE = re.compile(r"[A-Za-z_][\w.:]*!?$")
_FUNC_RES = [re.compile(p) for p in (
    r"\bfn\s+(\w+)",                                   # Rust
    r"\bfunction\s+(\w+)",                             # JS
    r"\bfunc\s+(?:\([^)]*\)\s*)?(\w+)",                # Go
    r"\bfun\s+(\w+)",                                  # Kotlin
    r"^\s*(?!(?:if|else|while|for|return|match|let|var|const|switch|await|new|throw)\b)"
    r"(?:public|private|protected|internal|static|async|override|virtual|\s)*"
    r"[\w<>\[\],.?]+\s+(\w+)\s*\([^;]*$",              # C#/Java/C method headers
    r"^\s*(?!(?:if|else|while|for|return|match|switch|await|new|throw)\b)"
    r"(?:async\s+)?(\w+)\s*\([^)]*\)\s*(?::\s*[\w<>\[\]|. ]+)?\s*\{",   # TS class methods
)]
_RUST_FIELD_RE = re.compile(r"\{\{|\}\}|\{([^{}]*)\}")


@dataclass
class FormatCall:
    """
    Represents a format call found in the source code, such as println! or format!.

    Attributes:
        names (List[str]): List of call names (e.g., println!, format!).
        arg (int): The index of the argument that contains the format string.
        wrap (str): The replacement string format, e.g., '"{}", {lookup}'.
        style (str): The placeholder syntax used (e.g., "rust").
    """
    names: List[str]                 # call names, e.g. println!, format!
    arg: int = 0                     # which argument is the format string
    wrap: str = '"{}", {lookup}'     # what replaces the literal and its arguments
    style: str = "rust"              # placeholder syntax: rust ({}, {name}, {0}, {:?})


@dataclass
class _Token:
    """
    Represents a token extracted from the source code during scanning.

    Attributes:
        kind (str): The type of the token (e.g., 'str', 'open', 'close', 'comma', 'word', 'other').
        start (int): The starting index of the token in the source code.
        end (int): The ending index of the token in the source code.
        text (str): The decoded text content of the token. For 'str', this is the decoded text.
        exprs (List[str]): List of expression strings embedded within the token (for template literals).
        specs (List[str]): List of specification strings associated with embedded expressions.
        plain (bool): True if the literal is plain text (not raw or byte string).
    """
    kind: str                        # str, open, close, comma, word, other
    start: int
    end: int
    text: str = ""                   # str: the decoded text with \0 for interpolations
    exprs: List[str] = field(default_factory=list)
    specs: List[str] = field(default_factory=list)
    plain: bool = True               # str: a literal that may be text (not raw/bytes)


def _decode(body: str) -> str:
    """
    Decodes escape sequences within a string body.

    Args:
        body (str): The string content containing potential escapes.

    Returns:
        str: The decoded string.
    """
    out, i = [], 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in _ESCAPES:
                out.append(_ESCAPES[nxt])
                i += 2
                continue
            match = re.match(r"u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})", body[i + 1:])
            if match:
                out.append(chr(int(next(g for g in match.groups() if g), 16)))
                i += 1 + match.end()
                continue
            out.append(body[i:i + 2])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _quoted_end(code: str, i: int, quote: str, escapes: bool = True) -> int:
    """
    Finds the index immediately following the closing quote of a literal that started at index i.

    Args:
        code (str): The source code string.
        i (int): The starting index of the literal.
        quote (str): The character used for quoting (e.g., '"' or "'").
        escapes (bool): Whether to respect backslash escapes.

    Returns:
        int: The index just after the closing quote, or len(code) if not found.
    """
    j = i + 1
    while j < len(code):
        ch = code[j]
        if escapes and ch == "\\":
            j += 2
            continue
        if ch == quote:
            return j + 1
        if ch == "\n" and quote != "`" and escapes:
            return j                  # unterminated: stop at the line end
        j += 1
    return len(code)


def _interpolated(code: str, i: int, opener: str, close: str) -> Tuple[int, str, List[str], List[str]]:
    """
    Parses a literal containing embedded expressions (template literals or C# interpolated strings).

    Args:
        code (str): The source code string.
        i (int): The starting index of the literal.
        opener (str): The opening sequence for an expression (e.g., "${" or "{").
        close (str): The closing sequence for the literal (e.g., "`" or '"@').

    Returns:
        Tuple[int, str, List[str], List[str]]: A tuple containing:
            - The index after the literal ends.
            - The template string with placeholders (\0) and escaped braces.
            - A list of expression strings.
            - A list of specification strings.
    """
    parts, exprs, specs = [], [], []
    j, chunk = i + 1, []
    while j < len(code):
        ch = code[j]
        if close == '"@' and code.startswith('""', j):
            chunk.append('"')
            j += 2
            continue
        if ch == "\\" and close != '"@':
            chunk.append(code[j:j + 2])
            j += 2
            continue
        if opener == "${" and code.startswith("${", j) or opener == "{" and ch == "{" and not code.startswith("{{", j):
            j += len(opener)
            depth, start = 1, j
            while j < len(code) and depth:
                if code[j] == "{":
                    depth += 1
                elif code[j] == "}":
                    depth -= 1
                elif code[j] in "\"'`":
                    j = _quoted_end(code, j, code[j]) - 1
                j += 1
            expr = code[start:j - 1]
            spec = ""
            if opener == "{":                       # C#: {expr,align:format}
                m = re.match(r"(.*?)((?:,[^:{}]*)?(?::[^{}]*)?)$", expr, re.S)
                expr, spec = m.group(1), m.group(2)
            parts.append(_decode("".join(chunk)).replace("{", "{{").replace("}", "}}"))
            parts.append("\0")
            exprs.append(expr.strip())
            specs.append(spec)
            chunk = []
            continue
        if opener == "{" and (code.startswith("{{", j) or code.startswith("}}", j)):
            chunk.append(code[j])
            j += 2
            continue
        if ch == close[0]:
            break
        chunk.append(ch)
        j += 1
    parts.append(_decode("".join(chunk)).replace("{", "{{").replace("}", "}}") if exprs else _decode("".join(chunk)))
    template = "".join(parts)
    if not exprs:
        template = template.replace("{{", "{").replace("}}", "}")
    return j + 1, template, exprs, specs


def tokenize(code: str, ext: str) -> List[_Token]:
    """
    Tokenizes the source code string based on the file extension.

    Args:
        code (str): The full source code content.
        ext (str): The file extension (e.g., 'rs', 'js').

    Returns:
        List[_Token]: A list of identified tokens.
    """
    tokens: List[_Token] = []
    i, n = 0, len(code)
    js = ext in JS_LIKE
    rust = ext == "rs"
    cs = ext == "cs"
    while i < n:
        ch = code[i]
        if code.startswith("//", i):
            i = code.find("\n", i)
            i = n if i < 0 else i
            continue
        if code.startswith("/*", i):
            end = code.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if rust and re.match(r"b?r(#*)\"", code[i:i + 10]) and not (i and (code[i - 1].isalnum() or code[i - 1] == "_")):
            m = re.match(r"b?r(#*)\"", code[i:])
            closer = '"' + m.group(1)
            end = code.find(closer, i + m.end())
            end = n if end < 0 else end + len(closer)
            tokens.append(_Token("str", i, end, _decode_raw(code[i + m.end():end - len(closer)]), plain=not code[i] == "b"))
            i = end
            continue
        if rust and code.startswith('b"', i) and not (i and code[i - 1].isalnum()):
            end = _quoted_end(code, i + 1, '"')
            tokens.append(_Token("str", i, end, "", plain=False))
            i = end
            continue
        if cs and (code.startswith('$@"', i) or code.startswith('@$"', i)):
            end, template, exprs, specs = _interpolated_verbatim(code, i + 2)
            tokens.append(_Token("str", i, end, template, exprs, specs))
            i = end
            continue
        if cs and code.startswith('$"', i):
            end, template, exprs, specs = _interpolated(code, i + 1, "{", '"')
            tokens.append(_Token("str", i, end, template, exprs, specs))
            i = end
            continue
        if cs and code.startswith('@"', i):
            j = i + 2
            while j < n:
                if code[j] == '"':
                    if code.startswith('""', j):
                        j += 2
                        continue
                    break
                j += 1
            tokens.append(_Token("str", i, j + 1, code[i + 2:j].replace('""', '"')))
            i = j + 1
            continue
        if js and ch == "/" and _regex_may_start(tokens):
            end = _regex_end(code, i)
            if end > 0:                                # /["|?*]/.test(n): its quotes are no strings
                tokens.append(_Token("other", i, end, code[i:end]))
                i = end
                continue
        if js and ch == "`":
            end, template, exprs, specs = _interpolated(code, i, "${", "`")
            tokens.append(_Token("str", i, end, template, exprs, specs))
            i = end
            continue
        if ch == '"' or (js and ch == "'"):
            end = _quoted_end(code, i, ch)
            tokens.append(_Token("str", i, end, _decode(code[i + 1:end - 1])))
            i = end
            continue
        if ch == "'":                                  # a char literal, or a Rust lifetime
            m = re.match(r"'(\\.[^']*|[^\\'])'", code[i:])
            i += m.end() if m else 1
            continue
        if ch in "([{":
            tokens.append(_Token("open", i, i + 1, ch))
            i += 1
            continue
        if ch in ")]}":
            tokens.append(_Token("close", i, i + 1, ch))
            i += 1
            continue
        if ch == ",":
            tokens.append(_Token("comma", i, i + 1))
            i += 1
            continue
        m = re.match(r"[A-Za-z_][\w]*(?:(?:::|\.)[A-Za-z_]\w*)*!?", code[i:])
        if m:
            tokens.append(_Token("word", i, i + m.end(), m.group(0)))
            i += m.end()
            continue
        if not ch.isspace():
            tokens.append(_Token("other", i, i + 1, ch))
        i += 1
    return tokens


_VALUE_WORDS_BEFORE_REGEX = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete",
                             "void", "throw", "yield", "await", "instanceof"}


def _regex_may_start(tokens: List[_Token]) -> bool:
    """
    Checks if a '/' token is likely the start of a regular expression literal, rather than division.

    Args:
        tokens (List[_Token]): The list of tokens processed so far.

    Returns:
        bool: True if the preceding context suggests a regex start.
    """
    if not tokens:
        return True
    prev = tokens[-1]
    if prev.kind in ("str", "close"):
        return False
    if prev.kind == "word":
        return prev.text in _VALUE_WORDS_BEFORE_REGEX
    if prev.kind == "other" and (prev.text.isalnum() or prev.text in "_$"):
        return False                                   # a digit: 10 / 2
    return True


def _regex_end(code: str, i: int) -> int:
    """
    Finds the index immediately after a regular expression literal starting at index i.

    Args:
        code (str): The source code string.
        i (int): The starting index of the regex literal (the '/').

    Returns:
        int: The index after the regex literal, or -1 if not found or if it spans multiple lines.
    """
    j, in_class = i + 1, False
    while j < len(code):
        ch = code[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "\n":
            return -1
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            j += 1
            while j < len(code) and code[j].isalpha():
                j += 1
            return j if j > i + 2 else -1
        j += 1
    return -1


def _decode_raw(body: str) -> str:
    """
    Returns the body string unmodified, used for raw string literals.

    Args:
        body (str): The raw string content.

    Returns:
        str: The raw string content.
    """
    return body


def _interpolated_verbatim(code: str, quote_at: int) -> Tuple[int, str, List[str], List[str]]:
    """
    Helper function to call _interpolated specifically for C# verbatim string literals.

    Args:
        code (str): The source code string.
        quote_at (int): The starting index of the verbatim string.

    Returns:
        Tuple[int, str, List[str], List[str]]: The result from _interpolated.
    """
    return _interpolated(code, quote_at, "{", '"@')


def _rust_format(template: str, args: List[str]) -> Optional[Tuple[str, List[str], List[str]]]:
    """
    Parses a Rust format string template against provided arguments to generate a placeholder template.

    Args:
        template (str): The format string literal content.
        args (List[str]): The arguments passed to the format call.

    Returns:
        Optional[Tuple[str, List[str], List[str]]]: A tuple containing (template with \\0 slots, exprs, specs),
        or None if an argument cannot be matched.
    """
    named = {}
    positional = []
    for arg in args:
        m = re.match(r"\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.+)$", arg, re.S)
        if m:
            named[m.group(1)] = m.group(2).strip()
        else:
            positional.append(arg.strip())
    out, exprs, specs, nxt = [], [], [], 0
    pos = 0
    for m in _RUST_FIELD_RE.finditer(template):
        out.append(template[pos:m.start()].replace("{", "{{").replace("}", "}}"))
        pos = m.end()
        if m.group(0) in ("{{", "}}"):
            out.append(m.group(0))
            continue
        inner = m.group(1)
        name, _, spec = inner.partition(":")
        name = name.strip()
        if name == "":
            if nxt >= len(positional):
                return None
            expr = positional[nxt]
            nxt += 1
        elif name.isdigit():
            if int(name) >= len(positional):
                return None
            expr = positional[int(name)]
        else:
            expr = named.get(name, name)              # inline captured identifier
        if spec:
            expr = f'format!("{{:{spec}}}", {expr})'
        out.append("\0")
        exprs.append(expr)
        specs.append("")
    out.append(template[pos:].replace("{", "{{").replace("}", "}}"))
    if not exprs:
        return template.replace("{{", "{").replace("}}", "}"), [], []
    return "".join(out), exprs, specs


def _function_at(lines: List[str], line_no: int) -> str:
    """
    Searches backwards from a given line number to find the name of the function or method
    that contains the literal.

    Args:
        lines (List[str]): All lines of the source code.
        line_no (int): The line number where the literal was found.

    Returns:
        str: The name of the containing function, or an empty string if none is found.
    """
    for idx in range(line_no - 1, max(-1, line_no - 400), -1):
        text = lines[idx]
        for rx in _FUNC_RES:
            m = rx.search(text)
            if m and m.group(1) not in ("if", "for", "while", "switch", "catch", "return", "match", "new"):
                return m.group(1)
    return ""


def index(code: str, ext: str, skip_calls: Optional[List[str]] = None,
          format_calls: Optional[List[FormatCall]] = None) -> List[Literal]:
    """
    Indexes all string literals within the provided source code.

    This function scans the code to identify string literals, template literals, and
    format calls, returning a list of structured Literal objects.

    Args:
        code (str): The source code content to analyze.
        ext (str): The file extension of the code.
        skip_calls (Optional[List[str]]): A list of function names whose calls should be ignored during indexing.
        format_calls (Optional[List[FormatCall]]): A list of pre-parsed format call structures.

    Returns:
        List[Literal]: A list of Literal objects found in the code, ordered by appearance.
    """
    skip = set(skip_calls or [])
    formats: Dict[str, FormatCall] = {}
    for call in format_calls or []:
        for name in call.names:
            formats[name] = call
    tokens = tokenize(code, ext)
    lines = code.splitlines()
    out: List[Literal] = []
    stack: List[Dict] = []          # open brackets: {"name": call name, "args": index, "skip": bool, "open": start_index}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.kind == "open":
            prev = tokens[i - 1] if i else None
            name = _call_name(tokens, i) if tok.text == "(" else ""
            if prev is not None and prev.kind == "other" and prev.text == "!" and i >= 2 and tokens[i - 2].kind == "word":
                name = tokens[i - 2].text + "!"
            inherited = bool(stack and stack[-1]["skip"])
            stack.append({"name": name, "arg": 0, "skip": inherited or _matches(name, skip), "open": tok.start})
        elif tok.kind == "close":
            if stack:
                stack.pop()
        elif tok.kind == "comma":
            if stack:
                stack[-1]["arg"] += 1
        elif tok.kind == "str" and tok.plain and not (stack and stack[-1]["skip"]) and _compared(tokens, i):
            i += 1                       # event.key === 'Enter', case 'idle': a value, not a text
            continue
        elif tok.kind == "str" and tok.plain and not (stack and stack[-1]["skip"]):
            frame = stack[-1] if stack else None
            line_no = code.count("\n", 0, tok.start) + 1
            usage = lines[line_no - 1].strip() if line_no - 1 < len(lines) else ""
            call = formats.get(frame["name"]) if frame else None
            if call and frame["arg"] == call.arg and not tok.exprs:
                literal, consumed = _format_literal(code, tokens, i, call)
                if literal is not None:
                    literal.line, literal.function, literal.usage = line_no, _function_at(lines, line_no), usage
                    literal.start = tok.start
                    out.append(literal)
                    i = consumed
                    continue
            if ext in CONCAT:
                literal, consumed = _concatenation(code, tokens, i)
                if literal is not None:
                    literal.line, literal.function, literal.usage = line_no, _function_at(lines, line_no), usage
                    out.append(literal)
                    i = consumed
                    continue
            out.append(Literal(source=code[tok.start:tok.end], template=tok.text, exprs=list(tok.exprs),
                               specs=list(tok.specs), line=line_no, function=_function_at(lines, line_no),
                               usage=usage, start=tok.start))
        i += 1
    return out


def _call_name(tokens: List[_Token], i: int) -> str:
    """
    Determines the name of the function or method call associated with a token at index i (which is an opening parenthesis).

    Args:
        tokens (List[_Token]): The list of tokens.
        i (int): The index of the opening parenthesis token.

    Returns:
        str: The name of the call, or an empty string if it's not a clear function call.
    """
    j = i - 1
    if j >= 1 and _is(tokens[j], ".") and _is(tokens[j - 1], "?"):
        j -= 2                                       # optional call: a?.(
    elif j >= 0 and _is(tokens[j], ">"):
        depth = 0
        while j >= 0:                                # generic type arguments: f<A<B>, C>(
            tok = tokens[j]
            if _is(tok, ">"):
                depth += 1
            elif _is(tok, "<"):
                depth -= 1
                if depth == 0:
                    break
            elif tok.kind not in ("word", "comma", "other") or _is(tok, ";"):
                return ""
            j -= 1
        j -= 1
    return tokens[j].text if j >= 0 and tokens[j].kind == "word" else ""


def _is(tok: _Token, text: str) -> bool:
    """Checks if a token matches a specific text marker."""
    return tok.kind == "other" and tok.text == text


def _compared(tokens: List[_Token], i: int) -> bool:
    """
    Checks if the string literal at tokens[i] is an operand in a comparison operation (==, ===, !=, !==)
    or a switch case.

    Args:
        tokens (List[_Token]): The list of tokens.
        i (int): The index of the string literal token.

    Returns:
        bool: True if the token is part of a comparison or switch case.
    """
    def operator(a: int, b: int) -> bool:          # tokens[a..b] spell ==, ===, != or !==
        if a < 0 or b >= len(tokens):
            return False
        text = "".join(t.text for t in tokens[a:b + 1] if t.kind == "other")
        adjacent = all(tokens[n + 1].start == tokens[n].end for n in range(a, b))
        return adjacent and text in ("==", "===", "!=", "!==")
    if i and tokens[i - 1].kind == "word" and tokens[i - 1].text == "case":
        return True
    before = any(operator(i - n, i - 1) for n in (2, 3))
    after = any(operator(i + 1, i + n) for n in (2, 3))
    return before or after


def _operand_end(tokens: List[_Token], j: int) -> int:
    """
    Finds the index immediately after the operand starting at tokens[j].

    The operand ends before a top-level +, comma, ?, :, ;, comparison, or logical operator,
    or the closing bracket of the enclosing structure.

    Args:
        tokens (List[_Token]): The list of tokens.
        j (int): The index of the starting token of the operand.

    Returns:
        int: The index of the token immediately following the operand.
    """
    depth, k = 0, j
    while k < len(tokens):
        t = tokens[k]
        if t.kind == "open":
            depth += 1
        elif t.kind == "close":
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and (t.kind == "comma" or (t.kind == "other" and t.text in "+?:;=|&<>")):
            break
        k += 1
    return k


def _concatenation(code: str, tokens: List[_Token], i: int) -> Tuple[Optional[Literal], int]:
    """
    Identifies a sequence starting with a string literal followed by one or more '+' operands
    as a single concatenated Literal.

    Args:
        code (str): The source code.
        tokens (List[_Token]): The token list.
        i (int): The index of the initial string literal.

    Returns:
        Tuple[Optional[Literal], int]: The resulting Literal and the index after the entire concatenation sequence.
    """
    def plus_at(k: int) -> bool:
        return (k + 1 < len(tokens) and _is(tokens[k], "+") and not _is(tokens[k + 1], "+")
                and not _is(tokens[k + 1], "=") and tokens[k + 1].start > tokens[k].end - 1)

    if not plus_at(i + 1):
        return None, i + 1
    first = tokens[i]
    parts: List[Tuple[str, _Token, str]] = [("str", first, "")]
    k, end = i + 1, first.end
    while plus_at(k):
        j = k + 1
        if tokens[j].kind == "str" and tokens[j].plain:
            parts.append(("str", tokens[j], ""))
            end, k = tokens[j].end, j + 1
            continue
        stop = _operand_end(tokens, j)
        if stop == j:
            break
        parts.append(("expr", tokens[j], code[tokens[j].start:tokens[stop - 1].end]))
        end, k = tokens[stop - 1].end, stop
    if len(parts) == 1:
        return None, i + 1
    has_exprs = any(kind == "expr" or tok.exprs for kind, tok, _ in parts)
    template, exprs, specs = [], [], []
    for kind, tok, src in parts:
        if kind == "expr":
            template.append("\0")
            exprs.append(src.strip())
            specs.append("")
        elif tok.exprs:
            template.append(tok.text)              # a template literal: braces already escaped
            exprs += tok.exprs
            specs += tok.specs
        else:
            template.append(tok.text.replace("{", "{{").replace("}", "}}") if has_exprs else tok.text)
    return Literal(source=code[first.start:end], template="".join(template), exprs=exprs, specs=specs,
                   start=first.start), k


def _matches(name: str, skip: set) -> bool:
    """
    Checks if a given call name matches any name in the skip set, considering variations like 'name!' or 'name.subcall'.

    Args:
        name (str): The call name to check.
        skip (set): The set of names to skip.

    Returns:
        bool: True if the name matches any entry in the skip set.
    """
    if not name:
        return False
    bare = name.rstrip("!")
    return any(name == s or bare == s.rstrip("!") or bare.endswith("." + s.rstrip("!"))
               or bare.endswith("::" + s.rstrip("!")) for s in skip)


def _format_literal(code: str, tokens: List[_Token], i: int, call: FormatCall) -> Tuple[Optional[Literal], int]:
    """
    Processes a string literal that is part of a format call (e.g., println!("..."))
    to generate a Literal object containing placeholders for arguments.

    Args:
        code (str): The source code.
        tokens (List[_Token]): The token list.
        i (int): The index of the format string literal token.
        call (FormatCall): The structure defining the format call.

    Returns:
        Tuple[Optional[Literal], int]: The resulting Literal and the index after the entire call structure.
    """
    depth, j, args, arg_start = 0, i + 1, [], None
    while j < len(tokens):
        t = tokens[j]
        if t.kind == "open":
            depth += 1
        elif t.kind == "close":
            if depth == 0:
                break
            depth -= 1
        elif t.kind == "comma" and depth == 0:
            if arg_start is not None:
                args.append(code[arg_start:t.start])
            arg_start = t.end
        j += 1
    if j >= len(tokens):
        return None, i + 1
    if arg_start is not None:
        last = code[arg_start:tokens[j].start]
        if last.strip():
            args.append(last)
    tok = tokens[i]
    if call.style != "rust":
        return None, i + 1
    parsed = _rust_format(tok.text, args)
    if parsed is None:
        return None, i + 1
    template, exprs, specs = parsed
    if not args:                         # println!("text"): only the literal; still wrapped
        end = tok.end
    else:
        end = tokens[j].start
        while end > tok.end and code[end - 1] in " \t\r\n,":
            end -= 1
    return Literal(source=code[tok.start:end], template=template, exprs=exprs, specs=specs, wrap=call.wrap), j
