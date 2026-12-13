"""The ``.lang`` catalog format, shared by LocaleService (reads it at runtime) and ``ai localize``
(writes it).

    // a comment
    @[group.key]
    The value, on the lines below the key.
    Blank lines inside a value are kept; blank lines around it are not.

Limits of the format, which writers must respect (see ``lang_problem``): a value can't start or
end with whitespace or a line break (they are trimmed), keeps no trailing spaces on its lines,
and none of its lines can start with ``//`` (a comment) or look like a key (``@[...]``).
"""

import re
from typing import Dict, Iterable, List, Optional, Tuple

KEY_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*$")


def _is_key_line(stripped: str) -> bool:
    """Checks if a stripped string matches the format of a key declaration line."""
    return stripped.startswith("@[") and stripped.endswith("]")


def parse_lang(text: str) -> Dict[str, str]:
    """
    Parses the content of a .lang file string into a dictionary of keys and values.

    Note: If duplicate keys exist, the last one encountered in the file wins.

    Args:
        text: The raw string content of the .lang file.

    Returns:
        A dictionary mapping language keys (str) to their associated values (str).
    """
    entries: Dict[str, str] = {}
    current_key: Optional[str] = None
    buffer: List[str] = []

    def flush() -> None:
        """Processes the buffered lines associated with the current key and stores them."""
        if current_key is None:
            return
        start, end = 0, len(buffer)
        while start < end and buffer[start] == "":
            start += 1
        while end > start and buffer[end - 1] == "":
            end -= 1
        entries[current_key] = "\n".join(buffer[start:end])

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("//"):
            continue
        if _is_key_line(stripped):
            flush()
            current_key = stripped[2:-1].strip()
            buffer = []
        elif current_key is not None:
            buffer.append(raw_line.rstrip())
    flush()
    return entries


def lang_problem(key: str, value: str) -> Optional[str]:
    """
    Validates if a given (key, value) pair adheres to all constraints of the .lang format.

    Args:
        key: The language key string.
        value: The corresponding value string.

    Returns:
        None if the pair is valid, or a string describing the specific violation.
    """
    if not KEY_RE.match(key or ""):
        return f"invalid key '{key}'"
    if not value or not value.strip():
        return "empty value"
    if value != value.strip():
        return "starts or ends with whitespace or a line break"
    for line in value.split("\n"):
        stripped = line.strip()
        if line != line.rstrip():
            return "a line ends with spaces"
        if stripped.startswith("//"):
            return "a line starts with '//'"
        if _is_key_line(stripped):
            return "a line looks like a key"
    if parse_lang(format_lang([(key, value)])).get(key) != value:
        return "does not read back unchanged"
    return None


def format_lang(entries: Iterable[Tuple[str, str]]) -> str:
    """
    Formats a collection of (key, value) tuples into the standard .lang file string format.

    Args:
        entries: An iterable of tuples, where each tuple is (key, value).

    Returns:
        A string representing the complete .lang file content.
    """
    blocks = [f"@[{key}]\n{value}" for key, value in entries]
    return "\n\n".join(blocks) + ("\n" if blocks else "")