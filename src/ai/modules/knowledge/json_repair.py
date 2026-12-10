"""
Recovers malformed JSON written by small LLMs (ported from the json_repair.py tool in ~/.source).

Each kind of problem is handled by a "fixer" (a function str -> str), applied in order. The
knowledge builder uses ``repair`` on JSON output that doesn't parse: the repaired text is only
used when it parses, so a repair never makes an output worse.

Fixers (default order):
    comments  "// ..." and "/* ... */" comments outside strings are removed.
    endquote  A string value opened with '"' but closed with "'" on its own line.
    quotes    Unescaped quotes inside a string value, on pretty-printed lines.
    escapes   Invalid backslash escapes inside strings ("\\$" and "\\'" lose the backslash,
              any other invalid "\\X" becomes "\\\\X").
    brackets  Unbalanced "{...}" / "[...]" blocks: an extra, wrong or missing closer is
              chosen by simulating the rest of the text; blocks left open are closed.
    flatten   '"id": "x": {...}' inside an object is flattened into the same object.
    commas    Missing commas between values in arrays and objects.
"""

import json
import re
from typing import Iterable, Optional, Tuple
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.knowledge.json_repair.{key}", **kwargs)


# --------------------------------------------------------------------------
# FIXERS
# --------------------------------------------------------------------------

VALID_ESCAPES = set('"\\/bfnrt')
HEX = set("0123456789abcdefABCDEF")
DROP_BACKSLASH = set("$'")  # "\$" -> "$", "\'" -> "'"


def fix_escapes(text: str) -> str:
    """Repairs invalid backslash escapes found inside JSON strings."""
    out = []
    i, n = 0, len(text)
    in_string = False

    while i < n:
        ch = text[i]

        if not in_string:
            if ch == '"':
                in_string = True
            out.append(ch)
            i += 1
            continue

        if ch == '"':
            in_string = False
            out.append(ch)
            i += 1
            continue

        if ch != "\\":
            out.append(ch)
            i += 1
            continue

        # Backslash inside a string
        nxt = text[i + 1] if i + 1 < n else ""

        if nxt in VALID_ESCAPES and nxt != "":
            out.append(ch + nxt)
            i += 2
        elif nxt == "u" and len(text) >= i + 6 and all(c in HEX for c in text[i + 2:i + 6]):
            out.append(text[i:i + 6])
            i += 6
        elif nxt in DROP_BACKSLASH and nxt != "":
            out.append(nxt)
            i += 2
        else:
            # Invalid escape (\A, \P, \u without hex, ...): keep the backslash literally
            out.append("\\\\")
            i += 1

    return "".join(out)


_KEY_LINE = re.compile(r'^(\s*"(?:[^"\\]|\\.)*"\s*:\s*)"(.*)"(\s*,?\s*)$')
_ITEM_LINE = re.compile(r'^(\s*)"(.*)"(\s*,?\s*)$')
_STARTS_WITH_KEY = re.compile(r'^\s*"(?:[^"\\]|\\.)*"\s*:')


_KEY_SQ_LINE = re.compile(r'^(\s*"(?:[^"\\]|\\.)*"\s*:\s*)"([^"]*)\'(\s*,?\s*)$')
_ITEM_SQ_LINE = re.compile(r'^(\s*)"([^"]*)\'(\s*,?\s*)$')


def fix_endquote(text: str) -> str:
    """Fixes string values opened with '"' but closed with "'"."""
    out = []
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        eol = raw[len(body):]

        m = _KEY_SQ_LINE.match(body)
        if not m and not _STARTS_WITH_KEY.match(body):
            m = _ITEM_SQ_LINE.match(body)

        if m and not (m.group(2).endswith("\\") and not m.group(2).endswith("\\\\")):
            body = m.group(1) + '"' + m.group(2) + '"' + m.group(3)

        out.append(body + eol)
    return "".join(out)


def _escape_bare_quotes(value: str) -> str:
    """Escapes '"' not already escaped; other escapes are copied as-is."""
    out = []
    i, n = 0, len(value)
    while i < n:
        ch = value[i]
        if ch == "\\" and i + 1 < n:
            out.append(value[i:i + 2])
            i += 2
            continue
        out.append('\\"' if ch == '"' else ch)
        i += 1
    return "".join(out)


def _fragment_is_valid(fragment: str, wrap: str) -> bool:
    """True if the line parses on its own inside {...} or [...].

    Invalid backslash escapes are repaired first, so a line that is only
    broken by them (another fixer's job) is not mistaken for a quote problem.
    """
    body = fix_escapes(fragment).strip().rstrip(",")
    try:
        json.loads(wrap[0] + body + wrap[1])
        return True
    except json.JSONDecodeError:
        return False


def _invalid_only_by_quotes(value: str) -> bool:
    """True if the value has bare quotes (so escaping them changes something)."""
    return _escape_bare_quotes(value) != value


def fix_quotes(text: str) -> str:
    """Escapes bare quotes inside string values written one per line."""
    out = []
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        eol = raw[len(body):]

        m = _KEY_LINE.match(body)
        wrap = "{}"
        if not m and not _STARTS_WITH_KEY.match(body):
            # A line starting with "key": is a property, never an array item
            m = _ITEM_LINE.match(body)
            wrap = "[]"

        if m and _invalid_only_by_quotes(m.group(2)) and not _fragment_is_valid(body, wrap):
            body = m.group(1) + '"' + _escape_bare_quotes(m.group(2)) + '"' + m.group(3)

        out.append(body + eol)
    return "".join(out)


def fix_comments(text: str) -> str:
    """Removes // and /* */ comments found outside JSON strings."""
    out = []
    i, n = 0, len(text)

    def drop_line_indent():
        # Remove spaces/tabs written before the comment on the same line
        while out and out[-1] in " \t":
            out.pop()

    while i < n:
        ch = text[i]

        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
            continue

        two = text[i:i + 2]
        if two == "//":
            drop_line_indent()
            end = text.find("\n", i)
            if end == -1:
                break
            i = end
            if not out or out[-1] == "\n":
                i += 1  # the line is now empty: drop its newline too
            continue

        if two == "/*":
            end = text.find("*/", i + 2)
            if end == -1:
                out.append(text[i:])  # unterminated: leave it
                break
            drop_line_indent()
            i = end + 2
            if (not out or out[-1] == "\n") and text[i:i + 1] == "\n":
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


OPEN_TO_CLOSE = {"{": "}", "[": "]"}
CLOSE_TO_OPEN = {"}": "{", "]": "["}


def _scan_cost(text: str, start: int, stack: list) -> int:
    """Simulates the rest of the text from `start` with a copy of `stack`.

    Every closer that does not match the top of the stack counts as one
    problem (and is skipped); every block still open at the end counts as one.
    Strings are skipped, so brackets inside them are ignored.
    """
    stack = list(stack)
    cost = 0
    i, n = start, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif ch in OPEN_TO_CLOSE:
            stack.append(ch)
        elif ch in CLOSE_TO_OPEN:
            if stack and stack[-1] == CLOSE_TO_OPEN[ch]:
                stack.pop()
            else:
                cost += 1
        i += 1
    return cost + len(stack)


def fix_brackets(text: str) -> str:
    """Balances "{...}" and "[...]" blocks, ignoring brackets inside strings."""
    out = []
    stack = []
    i, n = 0, len(text)

    while i < n:
        ch = text[i]

        if ch == '"':
            # Copy the whole string as-is
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                # Unterminated string: leave the rest untouched (not a block problem)
                out.append(text[i:])
                return "".join(out)
            out.append(text[i:j + 1])
            i = j + 1
            continue

        if ch in OPEN_TO_CLOSE:
            stack.append(ch)
            out.append(ch)
        elif ch in CLOSE_TO_OPEN:
            opener = CLOSE_TO_OPEN[ch]
            if stack and stack[-1] == opener:
                if len(stack) == 1 and text[i + 1:].lstrip().startswith(","):
                    pass  # closes the root, but the root goes on: extra closer, drop it
                elif ch == "]" and len(stack) >= 2 and stack[-2] == "{" \
                        and re.match(r"\s*,\s*[{\[]", text[i + 1:i + 201]):
                    pass  # array in an object followed by ", {": the array goes on
                else:
                    stack.pop()
                    out.append(ch)
            elif not stack:
                pass  # nothing open: extra closer, drop it
            else:
                # Mismatch. Candidates: (cost, emitted text, stack after).
                # Listed in tie-break order; the first with the lowest cost wins.
                candidates = [
                    # drop: this closer is extra
                    (1 + _scan_cost(text, i + 1, stack), "", stack),
                    # replace: the wrong closer was used for the open block
                    (1 + _scan_cost(text, i + 1, stack[:-1]), OPEN_TO_CLOSE[stack[-1]], stack[:-1]),
                ]
                if opener in stack:
                    # close: inner blocks were left open, close them first
                    depth = len(stack) - 1 - stack[::-1].index(opener)
                    inner = stack[depth + 1:]
                    emitted = "".join(OPEN_TO_CLOSE[o] for o in reversed(inner)) + ch
                    candidates.append(
                        (len(inner) + _scan_cost(text, i + 1, stack[:depth]), emitted, stack[:depth])
                    )
                _, emitted, new_stack = min(candidates, key=lambda c: c[0])
                out.append(emitted)
                stack = list(new_stack)
        else:
            out.append(ch)
        i += 1

    # Close blocks left open at the end (e.g. truncated output)
    if stack:
        result = "".join(out).rstrip()
        return result + "".join(OPEN_TO_CLOSE[o] for o in reversed(stack)) + "\n"
    return "".join(out)


PUNCTUATION = set("{}[]:,")
WHITESPACE = set(" \t\r\n")


def fix_commas(text: str) -> str:
    """Inserts missing commas between values in arrays and objects."""
    out = []           # output chunks
    stack = []         # [kind, state]; kind: "obj"/"arr"; state: see below
    last_value_end = None  # len(out) right after the last completed value
    prev_string_end = -1   # index in text right after the last string token
    i, n = 0, len(text)

    # obj states: "key" -> "colon" -> "value" -> "after"
    # arr states: "value" -> "after"

    def value_done():
        nonlocal last_value_end
        last_value_end = len(out)
        if stack:
            stack[-1][1] = "after"

    def insert_comma():
        out.insert(last_value_end, ",")

    while i < n:
        ch = text[i]
        top = stack[-1] if stack else None

        if ch in WHITESPACE:
            out.append(ch)
            i += 1
            continue

        # A token that starts a value or a key, read in full
        start = i
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                out.append(text[i:])  # unterminated string: leave the rest
                break
            token, i = text[i:j + 1], j + 1
        elif ch not in PUNCTUATION:
            j = i
            while j < n and text[j] not in PUNCTUATION and text[j] not in WHITESPACE and text[j] != '"':
                j += 1
            token, i = text[i:j], j
        else:
            token, i = ch, i + 1

        starts_value = token[0] not in "}]:,"

        # Missing comma? (not between glued strings: that is an unescaped quote)
        glued = token[0] == '"' and prev_string_end == start
        if token[0] == '"':
            prev_string_end = i
        if top and top[1] == "after" and starts_value and not glued:
            if top[0] == "arr" or (top[0] == "obj" and token[0] == '"'):
                insert_comma()
                top[1] = "key" if top[0] == "obj" else "value"

        if token == "{":
            out.append(token)
            stack.append(["obj", "key"])
        elif token == "[":
            out.append(token)
            stack.append(["arr", "value"])
        elif token in ("}", "]"):
            out.append(token)
            if stack:
                stack.pop()
            value_done()
        elif token == ":":
            out.append(token)
            if top and top[0] == "obj":
                top[1] = "value"
        elif token == ",":
            out.append(token)
            if top:
                top[1] = "key" if top[0] == "obj" else "value"
        else:
            out.append(token)
            if top and top[0] == "obj" and top[1] == "key" and token[0] == '"':
                top[1] = "colon"
            else:
                value_done()

    return "".join(out)


def _tokens(text: str):
    """Yields (kind, token) for JSON-like text.

    kind: "ws" (whitespace run), "str" (complete string), "open"/"close"
    ({ [ / } ]), ":" , ",", "lit" (any other run of characters) and
    "rest" (an unterminated string up to the end of the text).
    """
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in WHITESPACE:
            j = i
            while j < n and text[j] in WHITESPACE:
                j += 1
            yield "ws", text[i:j]
            i = j
        elif ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                yield "rest", text[i:]
                return
            yield "str", text[i:j + 1]
            i = j + 1
        elif ch in "{[":
            yield "open", ch
            i += 1
        elif ch in "}]":
            yield "close", ch
            i += 1
        elif ch in ":,":
            yield ch, ch
            i += 1
        else:
            j = i
            while j < n and text[j] not in PUNCTUATION and text[j] not in WHITESPACE and text[j] != '"':
                j += 1
            yield "lit", text[i:j]
            i = j


def fix_flatten(text: str) -> str:
    """Flattens '"key": "value": {props}' into '"key": "value", props'."""
    out = []      # output chunks
    stack = []    # "obj", "arr" or "flat" (a removed "{", its "}" must go too)
    sig = []      # last significant tokens as (kind, index in out)

    def strip_trailing_ws():
        while out and out[-1].strip() == "":
            out.pop()

    for kind, tok in _tokens(text):
        if kind == "ws":
            out.append(tok)
            continue

        if kind == "open" and tok == "{" and stack and stack[-1] in ("obj", "flat") \
                and [k for k, _ in sig[-3:]] == [":", "str", ":"]:
            # "key": "value": {  ->  "key": "value",
            colon_at = sig[-1][1]
            del out[colon_at + 1:]      # whitespace between ":" and "{"
            out[colon_at] = ","
            stack.append("flat")
            sig.append((",", colon_at))
            continue

        if kind == "close" and stack and stack[-1] == "flat" and tok == "}":
            stack.pop()
            strip_trailing_ws()
            if out and out[-1] == ",":
                out.pop()               # empty object or trailing comma
                strip_trailing_ws()
            sig.append(("str", len(out) - 1))  # behaves like the end of a value
            continue

        out.append(tok)
        if kind == "open":
            stack.append("obj" if tok == "{" else "arr")
        elif kind == "close" and stack:
            stack.pop()
        sig.append((kind, len(out) - 1))
        if kind == "rest":
            break

    return "".join(out)


FIXERS = {
    "comments": fix_comments,
    "endquote": fix_endquote,
    "quotes": fix_quotes,
    "escapes": fix_escapes,
    "brackets": fix_brackets,
    "flatten": fix_flatten,
    "commas": fix_commas,
}

# --------------------------------------------------------------------------
# CORE
# --------------------------------------------------------------------------


def parse_error(text: str):
    """Returns None if text is valid JSON, otherwise the error message."""
    try:
        json.loads(text)
        return None
    except json.JSONDecodeError as e:
        return _t("error.json_decode_error", msg=e.msg, lineno=e.lineno, colno=e.colno)


def repair_text(text: str, fixers) -> Tuple[str, Optional[str]]:
    """Applies fixers in order. Returns (new_text, error_or_None)."""
    for name in fixers:
        text = FIXERS[name](text)
    return text, parse_error(text)


def repair(text: str, fixers: Optional[Iterable[str]] = None) -> Optional[str]:
    """The repaired text when it parses after the fixers (all by default), else None."""
    repaired, error = repair_text(text, list(fixers) if fixers is not None else list(FIXERS))
    return repaired if error is None else None
